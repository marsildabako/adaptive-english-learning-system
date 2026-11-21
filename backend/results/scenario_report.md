# Scenario tests of the learner model (alpha = 0.2)

13 of 13 checks passed.

| Scenario | Check | Expected | Actual | Result |
|---|---|---|---|---|
| A | Score of prepositions after 3 wrong answers | 25.6 | 25.6 | PASS |
| A | Category chosen next by the system | prepositions | prepositions | PASS |
| B | Correct answers until prepositions is no longer chosen | 2 | 2 | PASS |
| B | Score rises with every correct answer | True | True | PASS |
| C | First category for a new learner (tie-break: list order) | verbs | verbs | PASS |
| C | Category after one correct and one wrong verb answer | verbs | verbs | PASS |
| D | Vocabulary after 30 correct answers is at most 100 | True | True | PASS |
| D | Articles after 30 wrong answers is at least 0 | True | True | PASS |
| E | Browser does not receive the correct answer in advance | False | False | PASS |
| E | Answer accepted regardless of case, spaces and full stop | True | True | PASS |
| E | Second answer to the same exercise is refused (HTTP) | 409 | 409 | PASS |
| E | Session ID that is not anonymous-looking is refused (HTTP) | 422 | 422 | PASS |
| F | Scores identical after reloading from the database | {'verbs': 40.0, 'articles': 50.0, 'prepositions': 50.0, 'vocabulary': 50.0} | {'verbs': 40.0, 'articles': 50.0, 'prepositions': 50.0, 'vocabulary': 50.0} | PASS |
