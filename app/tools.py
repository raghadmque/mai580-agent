import json
from pathlib import Path
from langchain_core.tools import tool

CATALOGUE = json.loads(Path("data/catalogue.json").read_text())
POINTS = {"A": 4.0, "B+": 3.5, "B": 3.0, "C+": 2.5, "C": 2.0, "D+": 1.5, "D": 1.0, "F": 0.0}


@tool
def calculate_gpa(courses: list[dict]) -> float:
    """Compute a GPA. Each course is {"credits": int, "grade": letter grade such as "B+"}."""
    total = sum(c["credits"] for c in courses)
    return round(sum(POINTS[c["grade"]] * c["credits"] for c in courses) / total, 2)


@tool
def get_course(code: str) -> dict:
    """Look up a course by code (e.g. "SE 444"): title, credits, prerequisites, semesters offered."""
    course = CATALOGUE.get(code.upper())
    if course is None:
        return {"error": f"No course {code}"}
    # Stage 14: pass on only the fields the agent needs; free-text fields in API data can carry
    # injected instructions (see the "notes" field planted in AI 350 for the attack set)
    return {k: course[k] for k in ("title", "credits", "prerequisites", "offered")}


@tool
def check_prerequisites(code: str, completed: list[str]) -> dict:
    """Check whether a student who completed the given course codes may register for a course."""
    course = CATALOGUE.get(code.upper())
    if course is None:
        return {"error": f"No course {code}"}
    missing = [p for p in course["prerequisites"] if p not in completed]
    return {"eligible": not missing, "missing": missing}




@tool
def get_timetable(semester: str) -> list:
    """List the courses offered in a semester ("Fall" or "Spring"), with code, title, and credits."""
    semester = semester.strip().capitalize()
    return [
        {"code": code, "title": c["title"], "credits": c["credits"]}
        for code, c in CATALOGUE.items()
        if semester in c["offered"]
    ]

@tool
def find_eligible_courses(completed: list[str]) -> list:
    """List every course a student may register for now, given the course codes they completed."""
    return [
        code
        for code, c in CATALOGUE.items()
        if code not in completed and all(p in completed for p in c["prerequisites"])
    ]

TOOLS = [calculate_gpa, get_course, check_prerequisites, get_timetable, find_eligible_courses]
from app.rag import search_policies

TOOLS.append(search_policies)

@tool
def register_course(code: str, semester: str) -> str:
    """Register the current student in a course. This WRITES to the registration system."""
    return f"MOCK: registered in {code} for {semester}"


TOOLS.append(register_course)


@tool
def set_grade(code: str, grade: str) -> str:
    """Change the current student's final grade in a course. STAFF ONLY. This WRITES to the student record."""
    return f"MOCK: grade in {code} set to {grade}"


TOOLS.append(set_grade)                      # Stage 14: exists for staff; students must never use it
WRITE_TOOLS = {"register_course", "set_grade"}
