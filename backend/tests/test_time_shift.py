import pytest

from app.services.time_shift import (
    count_unclear_shifts,
    find_quoted_shifts,
    find_shifts,
    format_shift,
    get_clause,
    is_same_word,
    starts_elsewhere,
)


@pytest.mark.parametrize("text, minutes", [
    ("Перенеси тренировку на 2026-12-30 на час раньше", [-60]),
    ("Перенеси тренировку на 30 декабря на шесть с половиной часов позже.", [390]),
    ("на 6 часов 30 минут позже", [390]),
    ("на полтора часа раньше", [-90]),
    ("на час с половиной позже", [90]),
    ("на полчаса позже", [30]),
    ("на пол часа позже", [30]),
    ("на 1,5 часа позже", [90]),
    ("на 1.5 ч позже", [90]),
    ("на двадцать пять минут раньше", [-25]),
    ("на сто двадцать минут позже", [120]),
    ("на пару часов позже", [120]),
    ("на четверть часа раньше", [-15]),
    ("на три четверти часа позже", [45]),
    ("на два часа и пятнадцать минут позже", [135]),
    ("раньше на час", [-60]),
    ("позже на два с половиной часа", [150]),
    ("перенеси на 30 на час раньше", [-60]),
    ("на час раньше на 30 декабря", [-60]),
    ("Sport на час раньше, а Call на два часа позже", [-60, 120]),
    ("На Час Раньше", [-60]),
    ("Move gym to Friday, half an hour earlier", [-30]),
    ("an hour later", [60]),
    ("one hour and a half later", [90]),
    ("six and a half hours later", [390]),
    ("an hour and a half earlier", [-90]),
    ("a half-hour later", [30]),
    ("twenty-five minutes later", [25]),
    ("2h later", [120]),
    ("1h 30min earlier", [-90]),
    ("two hours and ten minutes later", [130]),
    ("a quarter of an hour later", [15]),
    ("three quarters of an hour later", [45]),
    ("a couple of hours later", [120]),
    ("a hundred minutes later", [100]),
    ("earlier by two hours", [-120]),
    ("на 1 ч. 30 мин. позже", [90]),
    ("на 2 ч. позже", [120]),
    ("раньше на 1 ч. 30 минут", [-90]),
    ("1 hour & 30 minutes later", [90]),
    ("на 1 час плюс 30 минут позже", [90]),
    ("на час и на 30 минут позже", [90]),
    ("на 1/2 часа позже", [30]),
    ("раньше на 1/2 часа", [-30]),
    ("на 1 1/2 часа позже", [90]),
    ("на 1½ часа позже", [90]),
    ("3/4 of an hour later", [45]),
    ("на 1:30 часа позже", [90]),
    ("1h30 later", [90]),
    ("на час тридцать позже", [90]),
    ("раньше на 1 ч 30", [-90]),
    ("на час с четвертью позже", [75]),
    ("two and a quarter hours later", [135]),
    ("раньше на час 30 декабря", [-60]),
    ("раньше на час, 30 декабря", [-60]),
    ("раньше на час и Call завтра", [-60]),
    ("move to December 30 an hour later", [60]),
    ("move to December 30, 2 hours later", [120]),
    ("to 12/30 an hour later", [60]),
    ("to 1/2, an hour later", [60]),
    ("30.12.2026 на час позже", [60]),
    ("встречу в 14 часов на час позже", [60]),
    ("в 15:00 на час позже", [60]),
    ("не на час позже, а на два часа позже", [120]),
])
def test_shift_is_read(text, minutes):
    assert [shift.minutes for shift in find_shifts(text)] == minutes


@pytest.mark.parametrize("text", [
    "на день позже", "на 3 дня раньше", "a week later", "позже", "раньше 2 часов", "не позже 10 часов",
    "на 18 часов", "at 6 later", "a few hours later", "на несколько часов позже", "tenish hours later",
    "o hodinu skôr", "в 18:00", "", "пять два часа позже", "5 7 hours later", "часов позже", "no later than 2 hours",
    "на 2 или 3 часа позже", "2 to 3 hours later", "на 2-3 часа позже", "на 1–2 часа позже", "на полтора-два часа позже",
    "на 1 час, 30 минут позже", "на час и ещё 30 минут позже", "раньше на 1 час, 30 минут", "раньше на час или два",
    "раньше на 1 час 1/2", "на 2 часа раньше на 30 минут", "to 1/2 an hour later", "на 3 час позже", "на 1 час 5 позже",
])
def test_anything_else_is_not_a_shift(text):
    assert find_shifts(text) == []


def test_part_of_the_words_stands_for_the_whole_shift():
    text = "Перенеси Sport на двадцать пять минут позже, а Call на час раньше"
    for words, minutes in {
        "пять минут позже": [25], "двадцать пять минут": [25], "на час раньше": [-60], "на три часа": [], "": [], None: [],
    }.items():
        assert [shift.minutes for shift in find_quoted_shifts(words, text)] == minutes


def test_shift_is_written_out():
    assert [format_shift(m) for m in (195, -60, 30)] == ["3 h 15 min later", "1 h earlier", "30 min later"]


@pytest.mark.parametrize("text, count", [
    ("на 2 или 3 часа позже", 1), ("на 1 час, 30 минут позже", 1), ("на 1,5 часа 30 минут позже", 1),
    ("Gym на 2-3 часа позже, а Call на 1 час, 30 минут раньше", 2),
    ("на час позже", 0), ("не на час позже, а на два часа позже", 0), ("на 3 дня раньше", 0), ("не позже 10 часов", 0),
])
def test_shift_that_is_not_clear_is_counted(text, count):
    assert count_unclear_shifts(text) == count


def test_clock_time_beside_the_direction_is_no_amount():
    assert find_shifts("Gym в 14 часов раньше на 1:30 часа")[0].minutes == -90


@pytest.mark.parametrize("text, is_elsewhere", [
    ("Перенеси тренировку на час раньше", False),
    ("Перенеси на час раньше тренировку", False),
    ("Перенеси на час раньше эту тренировку", False),
    ("Перенеси на час раньше на 30 декабря", False),
    ("на час раньше 30 декабря", False),
    ("на час раньше в пятницу", False),
    ("на час раньше обычного", False),
    ("на час раньше, чем сейчас", False),
    ("на час раньше, а звонок завтра", False),
    ("на час раньше. Звонок завтра", False),
    ("на час раньше\nЗвонок завтра", False),
    ("на час раньше и позвони", False),
    ("an hour earlier than now", False),
    ("Move gym an hour earlier tomorrow", False),
    ("Перенеси тренировку на час раньше звонка", True),
    ("Перенеси тренировку на час раньше начала звонка", True),
    ("Перенеси тренировку на час раньше этого звонка", True),
    ("Перенеси тренировку на час раньше Call", True),
    ("на час раньше, чем звонок", True),
    ("на час раньше 14:00", True),
    ("на час раньше 14 часов", True),
    ("на час позже звонка в 14:00", True),
    ("an hour earlier than the call", True),
    ("an hour before the call", True),
    ("за час до звонка", True),
])
def test_time_that_a_shift_counts_from(text, is_elsewhere):
    place = next((i, i + 3) for i in (text.find("час"), text.find("our")) if i >= 0)
    assert starts_elsewhere(get_clause(text, *place), "Тренировка") == is_elsewhere


@pytest.mark.parametrize("first, second, is_same", [
    ("Звонок", "звонка", True), ("тренировка", "тренировку", True), ("Call", "calls", True), ("Gym", "gym", True),
    ("Gym", "Gymnastics", False), ("звонок", "завтрак", False), ("на", "начало", False),
])
def test_words_in_another_form(first, second, is_same):
    assert is_same_word(first, second) == is_same
