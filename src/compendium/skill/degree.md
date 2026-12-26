# Degree

Read the relevant schema in `<skill>/references/` before editing any record.

- `Degree.yaml` holds the grading scale (`grades`, `numeric_grades` or both), which attempts count (`retakes`), the year's term names (`terms`) and declared majors and minors (`student`).
- `Curriculum.yaml` holds the program's courses, their credits and requirements, the credits needed for the degree, elective pools, majors and minors.
- Each `Term.yaml` holds that term's courses and grades.

After every edit run `compendium degree check`. For a `Term.yaml` edit also run `compendium term check <term dir>`. Fix every error.

## The curriculum

Write `Curriculum.yaml` from what the university publishes for the program, from the source `AGENTS.md` names; without one, ask the user where it is published. Start it with `# Format: compendium skill, references/curriculum.schema.json`.

- Copy what the source states and nothing more. A requirement the source leaves blank is an `other` condition saying so; a slot it fills with "any elective" is an elective pool with the courses it names, or `[]`.
- A course the user takes that the curriculum does not list, such as an elective, is added with its credits when it is recorded in a `Term.yaml`, and to each pool it counts toward.
- With the curriculum, write `terms` in `Degree.yaml` from the university's academic calendar, so that the planner can name the terms ahead.
- When the user declares a major or minor, add it to `student` in `Degree.yaml`.

## Grades

- The grading scale and `retakes` in `Degree.yaml` come from the university's grading policy, from the source `AGENTS.md` names; without one, ask the user.
- Grades that are numbers, such as percentages, marks out of 20 or 1.0 to 5.0, are `numeric_grades`: the best, the worst and the lowest that passes. The commands then give averages instead of a GPA. A university that classifies a degree by weighted years, or rounds or drops grades by a rule of its own, has a rule the tools do not apply: write it into `AGENTS.md`, and work its result out from the averages the status gives.
- When a result comes out, set the course's `grade` in the `Term.yaml` of the term it was taken. A retake's grade goes on its entry in the later term; edit an earlier grade only to correct it, as when an incomplete grade becomes a fail.
- A term the record does not hold, such as one from before the compendium folder was set up, is recorded as its `name`, `number` and courses, each with its `code`, `name` and `grade`, and nothing else. Create its folder in `Terms/` named as `folders.term` in `.compendium/config.yaml` gives (or move the existing one to that name), then run `compendium term scaffold` and `check` on it: move any existing course folder to the name `check` asks for, with `git mv` when the compendium folder is a git repository.

## From what the user gives

For degree setup or updates, record everything the user supplies from a transcript, curriculum or new grades, whether in a file, photo, link or text.

1. The curriculum, as "The curriculum" says. If they supply no curriculum and `Curriculum.yaml` is missing, look for the one their university publishes for their program and the year they began, and say in the report which one it is. When you cannot find it, say that the Degree page needs it.
2. The courses and grades of every term the transcript shows, as "Grades" says, with the grading scale it states or the university publishes. What the records have no place for, such as transferred credit, goes in the report.
3. What is recorded already stays, unless what they gave corrects it. Say in the report what it corrected.

Never guess a grade, a credit or a requirement. Leave out what does not read or fit, and end the report with each question left for the user.

## Choosing courses

For what the user can take, what a course needs, credits, progress or the GPA, run `compendium degree status`; never work them out by hand while the command is there.

- "Can take" means every requirement holds; "if you pass" names the courses in progress it depends on. "Depends on what cannot be checked" lists what to confirm: an `other` condition. "Blocked" gives what is missing; a major or minor condition holds only for one declared in `Degree.yaml`, so a course for a major the user has chosen but not declared shows as blocked until it is added.
- The tools do not know whether a course is offered in a term, has seats or fits the timetable: say so, and ask for the offered courses when advice depends on them.
- Advise from the status: core courses and those that open the most come first, weighed against the user's load, goals and major, and against the university's rules in `AGENTS.md`. Where those rules change a result the command reports, such as a cap on the grade of a retake, give the corrected result and say why.
- For a target, such as the grades needed for a CGPA, work from the numbers the status gives.
