import json
import subprocess

import numpy as np
import pytest

from lostmars import final
from lostmars.gridfilter import Row
from lostmars.truth import MissingMarks


def git(home, *what):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *what], cwd=home, check=True, capture_output=True)


@pytest.fixture
def ready(tmp_path):
    """A small repository in which everything is in order for the final run."""
    repo, data = tmp_path / "repo", tmp_path / "data"
    repo.mkdir(), data.mkdir()
    git(repo, "init", "-q")
    (repo / "code.py").write_text("1")
    git(repo, "add", "."), git(repo, "commit", "-qm", "a"), git(repo, "tag", "final")
    (data / "key-sealed.json").write_text(json.dumps({"a": [11, 5], "b": [15, 6]}))
    marks = [dict(id="a", status="ok", e=1.0, n=2.0), dict(id="b", status="cant", e=0, n=0)]
    (data / "marks-sealed.json").write_text(json.dumps(marks))
    return repo, data


def allowed(ready, crash=None):
    repo, data = ready
    return final.check_ready(repo, data, repo / "final.md", crash)


def test_runs_when_everything_is_in_order(ready):
    marks = allowed(ready)
    assert marks.spots == {(11, 5): (1.0, 2.0)} and marks.cant_tell == 1


def test_refuses_without_the_tag(ready):
    git(ready[0], "tag", "-d", "final")
    with pytest.raises(SystemExit, match="tag"):
        allowed(ready)


def test_refuses_with_changed_or_new_files(ready):
    (ready[0] / "code.py").write_text("2")
    with pytest.raises(SystemExit, match="changed"):
        allowed(ready)
    git(ready[0], "checkout", "code.py")
    (ready[0] / "extra.py").write_text("3")
    with pytest.raises(SystemExit, match="changed"):
        allowed(ready)


def test_refuses_when_the_code_moved_on_from_the_tag(ready):
    (ready[0] / "code.py").write_text("2")
    git(ready[0], "commit", "-qam", "b")
    with pytest.raises(SystemExit, match="tag"):
        allowed(ready)
    with pytest.raises(SystemExit, match="never started"):
        allowed(ready, crash="a missing folder")
    final.note_start(*ready, None)
    allowed(ready, crash="a missing folder")


def test_refuses_with_missing_marks(ready):
    (ready[1] / "marks-sealed.json").write_text("[]")
    with pytest.raises(MissingMarks):
        allowed(ready)


def test_refuses_when_a_result_exists(ready):
    (ready[0] / "final.md").write_text("done")
    git(ready[0], "add", "."), git(ready[0], "commit", "-qm", "b"), git(ready[0], "tag", "-f", "final")
    for crash in (None, "a crash is no excuse"):
        with pytest.raises(SystemExit, match="once"):
            allowed(ready, crash)


def test_refuses_a_second_start_unless_the_first_crashed(ready):
    final.note_start(*ready, None)
    with pytest.raises(SystemExit, match="started"):
        allowed(ready)
    allowed(ready, crash="out of memory")


def row(photo, answer="NO", p=0.9, e=0.0):
    return Row(photo, e, 0.0, 1.0, p, answer, 60, 1.0)


def test_a_push_during_yes_is_told_apart():
    before = [row(0), row(1, "YES")]
    still = np.zeros(60)
    calm = final.push_result([row(0)], [row(i, "YES" if i == 4 else "NOT SURE") for i in range(1, 41)], still, still)
    assert calm == dict(noticed=True, wide=False, back=True)
    assert final.push_result(before, [row(i, "YES") for i in range(2, 42)], still, still)["wide"]
    # it said YES earlier, now says NOT SURE, but still searches 150 m around, so the push stays in sight
    after = [Row(i, 0.0, 0.0, 1.0, 0.9, "NO", 150, 1.0) for i in range(1, 41)]
    assert final.push_result([row(0, "NOT SURE")], after, still, still)["wide"]
    late = final.push_result([row(0)], [row(i, "YES" if i == 11 else "NO") for i in range(1, 41)], still, still)
    assert not late["noticed"]


def test_back_is_read_at_the_last_photo_in_the_air():
    after = [row(1, e=80), row(2, e=30), row(3, "NOT SURE", p=None, e=0)]
    assert not final.push_result([row(0)], after, np.zeros(9), np.zeros(9))["back"]


def example(flight, errors, answers):
    marked = [dict(photo=10 * k, log=20.0, alone=e + 1, full=e + 2, program=e, network=a, match="NOT SURE", match_err=e) for k, (e, a) in enumerate(zip(errors, answers))]
    pushes = [dict(noticed=True, wide=k == 0, back=k < 2) for k in range(4)]
    return dict(flight=flight, marked=marked, cant_tell=1, pushes=pushes, match_pushes=pushes)


def test_the_report_has_the_right_counts():
    found = [example(11, [1, 2, 12, 30], ["NO", "NOT SURE", "NO", "YES"]), example(15, [1, 1, 1, 1], ["NO"] * 4)]
    text = final.report(found, None)
    assert "| the program | 6 of 8 (75%) |" in text
    assert "| the log alone | 0 of 8 (0%) |" in text
    assert "| network | 5 of 6 (83%) |" in text  # NO when fine
    assert "| 1 of 6 (17%) |" in text  # wrong among all NO answers
    assert "| 1 of 2 (50%) |" in text  # lost photos on which it said NO
    # placed out of shown, then every method on that flight alone
    assert "| 11 | 4 of 5 | 0 of 4 (0%), 20.0 m | 2 of 4 (50%), 8.0 m | 2 of 4 (50%), 9.0 m | 2 of 4 (50%), 7.0 m |" in text
    assert "| all | 8 of 8 (100%) | 2 | 6 of 6 (100%) | 4 of 8 (50%) | 2 of 6 (33%) |" in text
    assert "30.0 m" in text


def test_nothing_lost_is_said_in_words_not_divided_by_zero():
    text = final.report([example(11, [1, 1], ["NO", "NO"])], None)
    assert "| none |" in text and "nan" not in text


def test_a_flight_nobody_could_place_still_shows_up():
    text = final.report([example(11, [], []), example(15, [1, 1], ["NO", "NO"])], None)
    assert "| 11 | 0 of 1 |" in text and "nan" not in text


def test_a_crash_is_told():
    assert "It ran again after a crash: out of memory" in final.report([example(11, [1], ["NO"])], "out of memory")


def test_the_browser_part_adds_up_all_flights():
    runs = [dict(number=11, flown=100, flownPlace=100, flownAnswer=99), dict(number=15, flown=300, flownPlace=299, flownAnswer=300)]
    text = final.browser_part(runs)
    assert "400 photos" in text and "99.75%" in text and "1 more" not in text


def test_never_happened_is_not_called_certain():
    never, always = np.array([[0, 1]] * 9, bool), np.array([[1, 1]] * 9, bool)
    assert final._range([never]) == final._range([always]) == "too few to say"
    assert " to " in final._range([np.array([[0, 1], [1, 1]] * 5, bool)])


def test_a_rerun_needs_the_very_same_marks(ready):
    final.note_start(*ready, None)
    file = ready[1] / "marks-sealed.json"
    file.write_text(file.read_text().replace("1.0", "1.5"))
    with pytest.raises(SystemExit, match="marks"):
        allowed(ready, crash="out of memory")


def test_every_crash_is_remembered(ready):
    for crash in (None, "out of memory", "a full disk"):
        final.note_start(*ready, crash)
    assert final.crashes(ready[1]) == "out of memory; then: a full disk"


def test_a_branch_called_final_is_not_the_tag(ready):
    git(ready[0], "tag", "-d", "final"), git(ready[0], "branch", "final")
    with pytest.raises(SystemExit, match="tag"):
        allowed(ready)
