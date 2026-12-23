from lostmars.lostcheck import LostCheck


def test_low_flight_is_not_sure():
    c = LostCheck(0.8, 0.3, 5)
    for _ in range(5):
        c.update(0.95, 1, 1)
    assert c.update(None, 1, 0) == "NOT SURE"


def test_answers():
    good, bad = LostCheck(0.8, 0.3, 5), LostCheck(0.8, 0.3, 5)
    assert [good.update(0.95, 1, 1) for _ in range(5)][-1] == "NO"
    assert [bad.update(0.05, 1, 1) for _ in range(5)][-1] == "YES"
    assert good.update(0.95, 9, 1) == "NOT SURE"


def test_one_bad_photo_does_not_flip_the_answer():
    c = LostCheck(0.8, 0.3, 5)
    for _ in range(10):
        c.update(0.95, 1, 0.2)
    assert c.update(0.0, 1, 0.2) != "YES"


def test_hovering_photos_still_count_a_little():
    c = LostCheck(0.8, 0.3, 5)
    for _ in range(10):
        c.update(0.95, 1, 0.2)
    answers = [c.update(0.0, 1, 0.0) for _ in range(40)]
    assert answers[-1] == "YES"
