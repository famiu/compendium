"""A university's grading scale and how it counts a course taken again, from grades,
numeric_grades and retakes in Degree.yaml."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal


@dataclass
class Scale:
    named: dict[str, dict]  # grade -> its entry in grades
    numeric: dict | None  # numeric_grades: best, worst and pass
    retakes: str = "latest"  # the attempts at a course that count: the latest, the best or all

    @classmethod
    def of(cls, degree: dict) -> Scale:
        return cls(
            {g["grade"]: g for g in degree.get("grades", [])},
            degree.get("numeric_grades"),
            degree.get("retakes", "latest"),
        )

    def __bool__(self) -> bool:
        return bool(self.named or self.numeric)

    @property
    def mean(self) -> str:
        """What the mean of a term's grades is called."""
        return "Average" if self.numeric else "GPA"

    @property
    def overall(self) -> str:
        """What the mean of all grades is called."""
        return "Overall average" if self.numeric else "CGPA"

    def number(self, grade: str) -> Decimal | None:
        """A grade of the numeric scale as a number, or None for any other."""
        if not self.numeric or not re.fullmatch(r"\d+(\.\d+)?", grade):
            return None
        ends = sorted((Decimal(self.numeric["best"]), Decimal(self.numeric["worst"])))
        return Decimal(grade) if ends[0] <= Decimal(grade) <= ends[1] else None

    def has(self, grade: str) -> bool:
        return grade in self.named or self.number(grade) is not None

    def points(self, grade: str) -> Decimal | None:
        """What a grade counts as in a mean, or None when it does not count."""
        if grade in self.named:
            points = self.named[grade].get("points")
            return None if points is None else Decimal(points)
        return self.number(grade)

    @property
    def lower_is_better(self) -> bool:
        return bool(self.numeric) and Decimal(self.numeric["best"]) < Decimal(self.numeric["worst"])

    def counted(self, grades: list[str]) -> list[str]:
        """Those of a course's grades, the earliest first, that the mean of all grades counts."""
        if self.retakes == "all":
            return grades
        points = {g: p for g in grades if (p := self.points(g)) is not None}
        if self.retakes == "best" and points:
            return [(min if self.lower_is_better else max)(points, key=points.__getitem__)]
        return grades[-1:]

    def passed(self, grades: list[str]) -> bool:
        """Whether a course with these grades, the earliest first, is passed."""
        return any(self.passes(g) for g in (grades[-1:] if self.retakes == "latest" else grades))

    def passes(self, grade: str) -> bool:
        if grade in self.named:
            return self.named[grade].get("pass", True)
        number = self.number(grade)
        if not self.numeric or number is None:
            raise ValueError(f"{grade!r} is not {self.described()}")
        need = Decimal(self.numeric["pass"])
        return number <= need if self.lower_is_better else number >= need

    def described(self) -> str:
        """The grades a course can get, for an error message."""
        return (
            " or ".join(
                x
                for x in ("one of grades" if self.named else "", "a number of numeric_grades" if self.numeric else "")
                if x
            )
            or "recorded: neither grades nor numeric_grades is"
        )
