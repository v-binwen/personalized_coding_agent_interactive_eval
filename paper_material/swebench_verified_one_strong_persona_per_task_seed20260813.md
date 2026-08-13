# SWE-bench Verified: One Strong Persona Per Task

- Seed: `20260813`
- Policy: keep tasks with at least one `decision=strong`; randomly select one strong persona per kept task; drop tasks with no strong match.
- Total tasks: `500`
- Kept tasks: `453`
- Dropped tasks: `47`
- Strong candidate count histogram: `{0: 47, 1: 68, 2: 305, 3: 71, 4: 9}`

## Kept Repo Counts

- `django`: `229`
- `sympy`: `53`
- `sphinx-doc`: `44`
- `matplotlib`: `33`
- `scikit-learn`: `32`
- `pytest-dev`: `19`
- `pydata`: `19`
- `pylint-dev`: `10`
- `psf`: `8`
- `astropy`: `4`
- `mwaskom`: `2`

## First 30 Selected Pairs

| # | Task | Selected persona | Strong candidates | Reason |
|---:|---|---|---:|---|
| 1 | `sphinx-doc__sphinx-8269` | `persona-2317790` | 2 | An open-source senior software engineer with strong Python and developer-tools experience could naturally maintain or review Sphinx internals. |
| 2 | `django__django-11790` | `persona-90187` | 2 | A product-team full-stack engineer with Python-web experience and high repository expertise could directly maintain Django-based authentication forms. |
| 3 | `django__django-16502` | `persona-641998` | 2 | Staff full-stack engineer on a Python-web product team would plausibly own framework-level HTTP behavior and regression testing. |
| 4 | `django__django-13741` | `persona-758585` | 2 | A Python-proficient full-stack engineer working in open source and security is well aligned with maintaining Django authentication forms. |
| 5 | `pytest-dev__pytest-7571` | `persona-2460452` | 3 | A staff-level software engineer with high Python, repository, and developer-tooling expertise could naturally review and fix a pytest fixture regression. |
| 6 | `django__django-13109` | `persona-2077711` | 2 | A full-stack software engineer with high Python and Python-web expertise could naturally debug Django ORM and ModelForm validation behavior. |
| 7 | `sphinx-doc__sphinx-10614` | `persona-355860` | 2 | A Python-proficient frontend engineer working on developer tools is a close fit for debugging Sphinx-generated HTML, SVG, and relative-link behavior. |
| 8 | `django__django-14534` | `persona-1826692` | 2 | This senior full-stack engineer has extensive web-services, Python-web, repository, and debugging experience directly relevant to Django internals. |
| 9 | `matplotlib__matplotlib-22719` | `persona-2367689` | 1 | A staff-level Python engineer working in a data/ML ecosystem is a realistic owner of Matplotlib conversion and deprecation-warning bugs. |
| 10 | `django__django-11880` | `persona-355860` | 2 | This software engineer has strong Python, Python-web ecosystem experience, high repository expertise, and a debugging-oriented enterprise role. |
| 11 | `django__django-12155` | `persona-1586816` | 2 | A senior full-stack engineer working on enterprise developer tools with strong Python expertise is well aligned with maintaining Django framework internals. |
| 12 | `scikit-learn__scikit-learn-15100` | `persona-510974` | 1 | A Python-proficient software engineer working in machine learning research could naturally debug scikit-learn text preprocessing internals. |
| 13 | `django__django-11551` | `persona-1586816` | 3 | A senior full-stack engineer with strong Python, repository, and maintenance experience could naturally debug Django framework validation regressions. |
| 14 | `sympy__sympy-21930` | `persona-1604700` | 2 | A research scientist working on open-source developer tools with high Python expertise is a credible owner or reviewer of SymPy printer behavior. |
| 15 | `django__django-14608` | `persona-1826692` | 2 | A senior full-stack engineer with high Python and repository expertise in Python web services is well suited to debugging Django framework internals. |
| 16 | `django__django-16136` | `persona-89278` | 1 | A software engineer on a Python web-services product team could naturally reproduce this Django async-view failure and add regression coverage. |
| 17 | `sphinx-doc__sphinx-8265` | `persona-1586816` | 1 | A senior software engineer with strong Python, developer-tools, repository, and maintenance expertise is a natural fit for debugging Sphinx signature rendering internals. |
| 18 | `django__django-11087` | `persona-1586816` | 1 | A senior full-stack engineer with strong Python expertise, enterprise maintenance experience, and high repository expertise could realistically debug and patch Django ORM deletion internals. |
| 19 | `django__django-10097` | `persona-90187` | 2 | A product-team full-stack engineer with high Python expertise, a Python-web ecosystem, and a security focus could realistically encounter and patch this Django validation defect. |
| 20 | `django__django-10914` | `persona-698326` | 2 | A senior security engineer on a Python-web product team could realistically maintain Django defaults affecting uploaded-file permissions. |
| 21 | `sphinx-doc__sphinx-9229` | `persona-1586816` | 1 | A senior Python-capable software engineer maintaining developer tooling is a natural fit for debugging Sphinx autodoc internals. |
| 22 | `sympy__sympy-13878` | `persona-1926717` | 2 | A senior open-source engineer with strong Python, Python data/ML, repository, and maintenance experience could naturally maintain SymPy statistics internals. |
| 23 | `django__django-13512` | `persona-641998` | 2 | A staff-level full-stack engineer on a Python-web product team would plausibly own Unicode display regressions affecting Django administration workflows. |
| 24 | `django__django-11239` | `persona-1659972` | 3 | A platform-team security engineer working on web services and Kubernetes with strong Python expertise would plausibly own secure PostgreSQL connectivity. |
| 25 | `django__django-13933` | `persona-1586816` | 1 | A senior full-stack engineer with strong Python expertise and an enterprise maintenance focus could realistically debug and patch Django form validation behavior. |
| 26 | `django__django-16139` | `persona-90187` | 2 | A product-team full-stack engineer with strong Python-web and repository expertise could be assigned this Django admin defect. |
| 27 | `django__django-15863` | `persona-1826692` | 2 | This senior full-stack engineer has high Python expertise, Python-web ecosystem experience, and substantial repository experience relevant to Django internals. |
| 28 | `django__django-14539` | `persona-641998` | 2 | A staff full-stack engineer working on Python web services would plausibly debug and test Django text-rendering utilities. |
| 29 | `django__django-15525` | `persona-334922` | 1 | A software engineer with strong Python expertise in the Python web ecosystem would plausibly debug Django ORM and serializer behavior in a startup application. |
| 30 | `sphinx-doc__sphinx-10673` | `persona-1586816` | 1 | A senior Python-capable software engineer working on developer tools with strong repository and maintenance experience could naturally implement this Sphinx toctree behavior. |

## Dropped Tasks

| Task | Reason | Existing match count |
|---|---|---:|
| `astropy__astropy-14365` | no strong persona match | 3 |
| `astropy__astropy-8707` | no strong persona match | 3 |
| `astropy__astropy-14508` | no strong persona match | 3 |
| `django__django-15569` | no strong persona match | 3 |
| `astropy__astropy-14096` | no strong persona match | 0 |
| `sympy__sympy-24539` | no strong persona match | 4 |
| `sympy__sympy-23824` | no strong persona match | 3 |
| `pydata__xarray-4966` | no strong persona match | 3 |
| `astropy__astropy-14369` | no strong persona match | 3 |
| `sympy__sympy-19954` | no strong persona match | 3 |
| `sympy__sympy-13647` | no strong persona match | 4 |
| `sympy__sympy-19346` | no strong persona match | 4 |
| `sympy__sympy-19495` | no strong persona match | 3 |
| `sympy__sympy-19783` | no strong persona match | 3 |
| `sympy__sympy-20590` | no strong persona match | 2 |
| `sympy__sympy-24213` | no strong persona match | 3 |
| `sympy__sympy-13974` | no strong persona match | 3 |
| `sympy__sympy-13551` | no strong persona match | 4 |
| `sympy__sympy-16886` | no strong persona match | 3 |
| `sympy__sympy-18199` | no strong persona match | 3 |
| `sympy__sympy-14711` | no strong persona match | 3 |
| `sympy__sympy-20801` | no strong persona match | 4 |
| `sympy__sympy-24066` | no strong persona match | 4 |
| `sympy__sympy-24443` | no strong persona match | 0 |
| `astropy__astropy-14598` | no strong persona match | 3 |
| `sympy__sympy-16450` | no strong persona match | 4 |
| `sympy__sympy-17139` | no strong persona match | 3 |
| `astropy__astropy-12907` | no strong persona match | 0 |
| `astropy__astropy-13236` | no strong persona match | 2 |
| `sympy__sympy-15599` | no strong persona match | 4 |
| `astropy__astropy-13398` | no strong persona match | 0 |
| `astropy__astropy-7606` | no strong persona match | 3 |
| `astropy__astropy-14539` | no strong persona match | 2 |
| `sympy__sympy-20428` | no strong persona match | 3 |
| `django__django-14765` | no strong persona match | 3 |
| `matplotlib__matplotlib-25775` | no strong persona match | 3 |
| `astropy__astropy-7166` | no strong persona match | 3 |
| `sympy__sympy-13877` | no strong persona match | 4 |
| `astropy__astropy-7336` | no strong persona match | 4 |
| `astropy__astropy-7671` | no strong persona match | 4 |
| `astropy__astropy-8872` | no strong persona match | 4 |
| `astropy__astropy-14995` | no strong persona match | 3 |
| `pydata__xarray-4356` | no strong persona match | 4 |
| `astropy__astropy-13579` | no strong persona match | 0 |
| `astropy__astropy-14309` | no strong persona match | 3 |
| `pallets__flask-5014` | no strong persona match | 3 |
| `pydata__xarray-6992` | no strong persona match | 2 |
