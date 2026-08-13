# SWE-bench Verified: Unique Strong Persona Assignment

- Seed: `20260813`
- Policy: maximum bipartite matching using only `decision=strong`; each persona can be used once; tasks not assigned are dropped.
- Total tasks: `500`
- Tasks with at least one strong persona: `453`
- Unique strong personas available: `106`
- Kept tasks: `103`
- Dropped tasks: `397`
- Dropped because no strong persona: `47`
- Dropped because unique-persona constraint exhausted candidates: `350`

## Kept Repo Counts

- `django`: `34`
- `sympy`: `16`
- `sphinx-doc`: `12`
- `scikit-learn`: `11`
- `pydata`: `8`
- `matplotlib`: `7`
- `pytest-dev`: `7`
- `pylint-dev`: `3`
- `astropy`: `3`
- `psf`: `1`
- `mwaskom`: `1`

## Selected Pairs

| # | Task | Selected persona | Strong candidates | Reason |
|---:|---|---|---:|---|
| 1 | `sphinx-doc__sphinx-8269` | `persona-2317790` | 2 | An open-source senior software engineer with strong Python and developer-tools experience could naturally maintain or review Sphinx internals. |
| 2 | `django__django-13741` | `persona-791162` | 2 | A senior full-stack startup engineer with strong Python and security experience could naturally debug Django admin and authentication form behavior. |
| 3 | `django__django-13109` | `persona-2077711` | 2 | A full-stack software engineer with high Python and Python-web expertise could naturally debug Django ORM and ModelForm validation behavior. |
| 4 | `matplotlib__matplotlib-22719` | `persona-2367689` | 1 | A staff-level Python engineer working in a data/ML ecosystem is a realistic owner of Matplotlib conversion and deprecation-warning bugs. |
| 5 | `scikit-learn__scikit-learn-15100` | `persona-510974` | 1 | A Python-proficient software engineer working in machine learning research could naturally debug scikit-learn text preprocessing internals. |
| 6 | `django__django-11551` | `persona-2213304` | 3 | A senior full-stack engineer in the Python web ecosystem with developer-tools and large-repository experience closely fits Django internals maintenance. |
| 7 | `sympy__sympy-21930` | `persona-721479` | 2 | An open-source research scientist with strong Python and developer-tools experience could naturally maintain or report a SymPy symbolic-printing defect. |
| 8 | `django__django-16136` | `persona-89278` | 1 | A software engineer on a Python web-services product team could naturally reproduce this Django async-view failure and add regression coverage. |
| 9 | `django__django-10914` | `persona-698326` | 2 | A senior security engineer on a Python-web product team could realistically maintain Django defaults affecting uploaded-file permissions. |
| 10 | `sympy__sympy-13878` | `persona-1656511` | 2 | A senior ML engineer working on open-source developer tools with strong Python and repository expertise could plausibly own scientific-library defects involving probability distributions. |
| 11 | `django__django-11239` | `persona-1447089` | 3 | A staff open-source engineer with strong Python, web-services, security, and repository-maintenance experience could naturally review or maintain Django database backend tooling. |
| 12 | `pylint-dev__pylint-4661` | `persona-270765` | 3 | An open-source software engineer with high Python and repository expertise is a realistic contributor or maintainer for Pylint internals. |
| 13 | `sphinx-doc__sphinx-10323` | `persona-1127465` | 1 | A Python-proficient software engineer working on developer tools and debugging multi-package repositories could naturally maintain Sphinx-based documentation tooling. |
| 14 | `django__django-13089` | `persona-1378695` | 2 | An enterprise full-stack web-services engineer with high Python and repository expertise could naturally diagnose a production Django cache failure. |
| 15 | `scikit-learn__scikit-learn-13124` | `persona-343805` | 3 | A Python data scientist in a research and data-analytics context would naturally rely on StratifiedKFold and notice ineffective random-state changes. |
| 16 | `scikit-learn__scikit-learn-14496` | `persona-822596` | 2 | A senior software engineer working in ML engineering and research with strong Python and repository skills could own this library-level bug fix. |
| 17 | `pytest-dev__pytest-5262` | `persona-1903054` | 4 | A staff backend engineer working on open-source developer tools with strong Python skills could realistically maintain or review this pytest fix. |
| 18 | `sympy__sympy-21379` | `persona-1492139` | 2 | A Python-heavy data scientist working in ML research could naturally debug SymPy expression transformations used before TensorFlow lambdification. |
| 19 | `psf__requests-1766` | `persona-758585` | 1 | An open-source Python-web engineer focused on security is a natural fit for fixing RFC compliance in Requests' Digest Auth implementation. |
| 20 | `matplotlib__matplotlib-24970` | `persona-596672` | 3 | This senior open-source data engineer has strong Python, repository, and debugging experience suited to scientific-library maintenance. |
| 21 | `sympy__sympy-15976` | `persona-189985` | 3 | This open-source research scientist combines strong Python skills with web UI and JavaScript experience relevant to MathML rendering. |
| 22 | `sympy__sympy-23534` | `persona-1926717` | 1 | A senior open-source software engineer with high Python expertise and a Python data/ML ecosystem could realistically maintain or debug SymPy internals. |
| 23 | `pytest-dev__pytest-10051` | `persona-1044300` | 2 | A Python-capable software engineer in QA/test engineering and the Python web ecosystem could naturally debug inconsistent caplog behavior. |
| 24 | `django__django-14011` | `persona-118931` | 3 | A senior engineer in Python web services with maintenance experience could naturally debug Django test-server concurrency and connection cleanup. |
| 25 | `matplotlib__matplotlib-13989` | `persona-406017` | 3 | This senior engineer combines data-analytics work, open-source maintenance, high Python expertise, and strong repository experience. |
| 26 | `sympy__sympy-20916` | `persona-1915967` | 3 | An open-source ML engineer with strong Python and repository expertise would plausibly contribute fixes to a scientific Python library such as SymPy. |
| 27 | `pytest-dev__pytest-5809` | `persona-1724222` | 3 | Staff QA engineer in enterprise developer tools with strong Python skills would plausibly own failures in pytest-based workflows. |
| 28 | `django__django-13195` | `persona-1875651` | 2 | An experienced backend engineer working in open source with strong Python and Python-web expertise could naturally review or fix Django HTTP cookie internals. |
| 29 | `django__django-14915` | `persona-717067` | 3 | A Python-web full-stack engineer on a web UI product team could naturally own custom Django select widgets and their upgrade regressions. |
| 30 | `sympy__sympy-21612` | `persona-2146953` | 3 | A senior open-source engineer with compiler expertise, high Python skill, and a maintenance focus could naturally own this parser bug. |
| 31 | `django__django-17029` | `persona-1405172` | 1 | An open-source backend engineer working on Python developer tooling could naturally debug Django registry state and cache invalidation issues exposed by typing tools. |
| 32 | `django__django-12209` | `persona-112286` | 2 | An experienced open-source engineer with high Python and Python-web expertise could realistically contribute a Django ORM compatibility fix. |
| 33 | `sphinx-doc__sphinx-9461` | `persona-355860` | 2 | A software engineer in the Python web and developer-tools ecosystem with high Python and repository expertise could plausibly implement this Sphinx fix. |
| 34 | `django__django-14376` | `persona-2038904` | 1 | A senior backend engineer with strong Python-web expertise and a maintenance focus could realistically modify Django database-backend internals. |
| 35 | `django__django-13406` | `persona-601479` | 2 | A senior backend engineer working in open source with high Python expertise and a Python-web ecosystem could realistically debug Django ORM serialization internals. |
| 36 | `django__django-16938` | `persona-1955725` | 1 | A Python-proficient backend engineer building web services at a startup could directly encounter this Django ORM serialization regression. |
| 37 | `scikit-learn__scikit-learn-14053` | `persona-131883` | 3 | A software engineer in a machine-learning research context with strong Python and repository skills is a direct fit for this library bug. |
| 38 | `astropy__astropy-13033` | `persona-1467769` | 3 | A senior Python software engineer in data analytics and research could naturally maintain scientific time-series table validation code. |
| 39 | `scikit-learn__scikit-learn-11578` | `persona-494138` | 2 | An ML-engineering research scientist with high Python and repository expertise is well suited to diagnose probabilistic scoring behavior in scikit-learn. |
| 40 | `django__django-15987` | `persona-2373802` | 2 | A senior Python web engineer focused on testing and maintenance could naturally debug Django fixture-loading internals. |
| 41 | `pydata__xarray-7393` | `persona-1784680` | 1 | A Python-proficient data scientist in the python-data-ml ecosystem could naturally encounter xarray dtype corruption while reshaping datasets. |
| 42 | `astropy__astropy-14182` | `persona-607124` | 2 | A Python-focused data scientist doing documentation work would plausibly use Astropy tables to generate reStructuredText documentation containing units. |
| 43 | `django__django-16256` | `persona-1955752` | 1 | A Python-focused backend engineer on a web-services platform team could naturally own debugging an async Django ORM related-manager regression. |
| 44 | `pydata__xarray-4695` | `persona-395426` | 1 | A Python-focused QA engineer working with Python data/ML tooling could naturally reproduce this xarray indexing defect and add a regression test. |
| 45 | `scikit-learn__scikit-learn-10297` | `persona-1106357` | 3 | A senior software engineer on a machine-learning platform team with strong Python and repository expertise could own this estimator-level library fix. |
| 46 | `sympy__sympy-18763` | `persona-296634` | 1 | An open-source Python engineer working on compilers could naturally debug expression precedence and parenthesization in SymPy's LaTeX printer. |
| 47 | `django__django-11211` | `persona-2485924` | 2 | An open-source full-stack engineer in the Python web ecosystem is a realistic contributor for a Django framework internals bug. |
| 48 | `django__django-11451` | `persona-1296022` | 3 | A staff backend engineer focused on security and platform maintenance has a strong occupational fit for authentication framework behavior and performance. |
| 49 | `django__django-11885` | `persona-1684298` | 1 | A senior full-stack engineer with database-domain, Python-web, and high Python expertise is a strong fit for Django ORM deletion-query optimization. |
| 50 | `django__django-15103` | `persona-1799749` | 1 | A senior platform engineer with strong Python, Python-web, and repository experience could maintain or review Django template utilities. |
| 51 | `sphinx-doc__sphinx-10435` | `persona-1218164` | 2 | A staff software engineer with high Python and repository expertise in developer tooling could realistically maintain Sphinx writer internals. |
| 52 | `django__django-13344` | `persona-90187` | 2 | A product-team engineer with strong Python, Python-web, and repository expertise could be assigned an ASGI middleware compatibility bug affecting a Django service. |
| 53 | `django__django-11133` | `persona-1819997` | 2 | A senior backend engineer specializing in databases and proficient in Python is well positioned to diagnose database-driver value types crossing an HTTP response boundary. |
| 54 | `django__django-16877` | `persona-1141661` | 3 | This senior security engineer works in the Python-web ecosystem on a platform team and is oriented toward framework feature development. |
| 55 | `pydata__xarray-2905` | `persona-1970313` | 2 | An experienced research scientist with high Python, coding, and repository expertise is well suited to investigate a NumPy/xarray coercion regression. |
| 56 | `matplotlib__matplotlib-20859` | `persona-1479028` | 2 | A research-oriented data-analytics engineer with strong Python and repository expertise would naturally use and debug advanced Matplotlib figure layouts. |
| 57 | `django__django-13212` | `persona-489598` | 1 | A senior backend engineer with strong Python, Python-web, repository, and maintenance experience is a natural fit for a Django validator change. |
| 58 | `pydata__xarray-6721` | `persona-1176982` | 1 | A research data scientist working in the Python data/ML ecosystem could naturally encounter xarray and Zarr lazy-loading performance bugs. |
| 59 | `sphinx-doc__sphinx-8638` | `persona-111182` | 2 | An open-source senior software engineer with high Python and repository expertise in developer tooling and Python web systems could naturally maintain Sphinx internals. |
| 60 | `sympy__sympy-22714` | `persona-1630796` | 2 | This open-source junior engineer has high Python and repository expertise plus compiler-focused debugging experience. |
| 61 | `pytest-dev__pytest-10356` | `persona-1009429` | 3 | A platform-team software engineer working in Python web and test engineering would plausibly own failures involving inherited pytest markers. |
| 62 | `sphinx-doc__sphinx-7454` | `persona-19490` | 2 | Staff-level developer-tools engineer with high Python and repository expertise could naturally own documentation infrastructure in an enterprise monorepo. |
| 63 | `django__django-12143` | `persona-403777` | 2 | A senior full-stack engineer working in open source on large web-service repositories could naturally maintain or review Django framework internals. |
| 64 | `pydata__xarray-4075` | `persona-1854982` | 2 | A research scientist with Python data/ML ecosystem and repository experience is a natural xarray user who could report this scientific-computing bug. |
| 65 | `scikit-learn__scikit-learn-13142` | `persona-1234765` | 2 | A research scientist in ML engineering with high Python and repository expertise plausibly works with scikit-learn estimator semantics. |
| 66 | `sympy__sympy-13615` | `persona-364916` | 2 | This open-source staff data scientist has strong Python, coding, repository, and maintenance experience relevant to a mathematical library bug. |
| 67 | `django__django-11265` | `persona-334922` | 1 | A Python-web software engineer building web services could naturally diagnose and patch a Django ORM query-generation bug. |
| 68 | `sphinx-doc__sphinx-8035` | `persona-385673` | 2 | A Python-web backend engineer in developer tools with strong Python and repository skills could naturally encounter this autodoc limitation. |
| 69 | `django__django-11149` | `persona-114249` | 2 | An enterprise security engineer working on Python web services is well positioned to review and fix Django permission enforcement. |
| 70 | `pytest-dev__pytest-5631` | `persona-925570` | 2 | An enterprise QA engineer working on Python web developer tooling and large monorepos would routinely investigate pytest collection regressions. |
| 71 | `pytest-dev__pytest-7324` | `persona-2443648` | 3 | A senior software engineer working on developer tools with strong Python and debugging skills is a natural fit for this compatibility bug. |
| 72 | `sphinx-doc__sphinx-9320` | `persona-2390141` | 2 | This senior engineer has high Python and repository expertise plus a developer-tools maintenance focus. |
| 73 | `sympy__sympy-11618` | `persona-156231` | 2 | A Python-proficient research scientist in data analytics with strong coding and repository expertise is a natural SymPy user and potential contributor. |
| 74 | `sympy__sympy-15345` | `persona-1604700` | 2 | A research scientist working on open-source developer tools with strong Python skills could maintain symbolic-expression serialization backends. |
| 75 | `sympy__sympy-12096` | `persona-911984` | 2 | An experienced open-source data scientist with high Python, coding, and repository expertise is a credible SymPy user and contributor. |
| 76 | `scikit-learn__scikit-learn-14894` | `persona-861460` | 2 | A Python-proficient data scientist working in machine-learning research would plausibly encounter this edge case while fitting sparse SVM models. |
| 77 | `pydata__xarray-4094` | `persona-1735722` | 2 | A senior data-engineering software engineer with high Python, coding, repository, open-source, and maintenance experience could realistically implement and review this xarray bug fix. |
| 78 | `scikit-learn__scikit-learn-13779` | `persona-1655556` | 2 | A senior data scientist working in open source with strong Python and repository expertise is a realistic scikit-learn user and contributor. |
| 79 | `django__django-13516` | `persona-641998` | 1 | A staff full-stack engineer on a Python web product team would plausibly debug Django migration output and contribute a regression fix. |
| 80 | `django__django-16801` | `persona-237683` | 1 | A staff backend engineer with high Python and repository expertise in web services could realistically diagnose and fix Django ORM model-initialization overhead. |
| 81 | `sympy__sympy-14531` | `persona-911705` | 2 | This open-source research engineer combines developer-tools work, Python expertise, and native code-generation experience relevant to SymPy printers. |
| 82 | `sympy__sympy-12481` | `persona-1554392` | 1 | A senior open-source software engineer with strong Python skills, a PhD, and data-analytics research experience could realistically maintain or debug SymPy internals. |
| 83 | `sympy__sympy-24562` | `persona-79587` | 2 | A senior machine-learning data scientist with strong Python and open-source repository expertise is a realistic SymPy user and contributor. |
| 84 | `sphinx-doc__sphinx-8593` | `persona-2048187` | 2 | This senior software engineer has high Python and debugging expertise in developer tools, fitting a Sphinx extension bug fix. |
| 85 | `sphinx-doc__sphinx-9367` | `persona-1742745` | 2 | An open-source software engineer with strong Python and repository familiarity is a plausible contributor to this focused Sphinx maintenance bug. |
| 86 | `django__django-13513` | `persona-2160737` | 2 | A staff backend engineer with high Python expertise and web-services maintenance experience is well aligned with debugging Django traceback internals. |
| 87 | `scikit-learn__scikit-learn-14983` | `persona-2299238` | 3 | A Python-capable software engineer in the machine-learning domain and open-source context is a realistic scikit-learn contributor or maintainer. |
| 88 | `matplotlib__matplotlib-25122` | `persona-681635` | 2 | A senior data scientist in ML engineering with strong Python and maintenance experience is well positioned to encounter incorrect window normalization in spectral analysis. |
| 89 | `sphinx-doc__sphinx-7590` | `persona-733850` | 2 | A staff backend engineer on a developer-tools platform team with strong Python, C++, and maintenance experience is a credible owner of this parser change. |
| 90 | `matplotlib__matplotlib-24570` | `persona-1997862` | 2 | An open-source QA engineer with strong Python, repository, and data-analytics expertise is well suited to a rendered-layout regression in Matplotlib. |
| 91 | `django__django-14500` | `persona-1826692` | 2 | A senior full-stack engineer with high Python expertise and a Python-web ecosystem is well aligned with Django migration internals. |
| 92 | `pytest-dev__pytest-6202` | `persona-2460452` | 2 | A staff software engineer in developer tooling with high Python, coding, and repository expertise could realistically review and maintain pytest report-generation internals. |
| 93 | `django__django-15732` | `persona-857815` | 2 | A staff backend engineer with strong Python experience maintaining enterprise web services is a natural owner of ORM migration failures. |
| 94 | `matplotlib__matplotlib-24627` | `persona-249747` | 2 | An open-source senior software engineer working in the Python machine-learning ecosystem is a plausible maintainer or contributor for this Matplotlib internals bug. |
| 95 | `django__django-13449` | `persona-1590205` | 3 | An enterprise full-stack engineer with high Python expertise could readily encounter this defect while implementing data-heavy Django features. |
| 96 | `pydata__xarray-6744` | `persona-304569` | 2 | A senior data scientist with strong Python and machine-learning experience is a likely xarray user who could encounter this rolling-window API bug. |
| 97 | `astropy__astropy-13977` | `persona-1603913` | 1 | A Python-focused senior engineer on a data-analytics platform team could realistically own NumPy-compatible array and unit interoperability bugs. |
| 98 | `pylint-dev__pylint-6903` | `persona-807438` | 2 | A software engineer working in the Kubernetes-platform ecosystem could own debugging of cgroup-aware CPU detection in a developer tool. |
| 99 | `pylint-dev__pylint-8898` | `persona-1586816` | 1 | A senior developer-tools engineer with high Python and repository expertise is a natural fit for debugging Pylint configuration parsing internals. |
| 100 | `sphinx-doc__sphinx-7748` | `persona-1872642` | 2 | A senior developer-tools engineer in a C++-native research environment with strong Python and C++ expertise could naturally debug Sphinx support for SWIG-generated overload signatures. |
| 101 | `scikit-learn__scikit-learn-13135` | `persona-924375` | 2 | A data scientist on an ML-focused platform team with strong Python and repository skills could own this estimator bug. |
| 102 | `pydata__xarray-3677` | `persona-541827` | 1 | An open-source ML engineer with strong Python and repository expertise in the Python data/ML ecosystem could naturally debug xarray API internals. |
| 103 | `mwaskom__seaborn-3187` | `persona-848258` | 1 | A Python data scientist in the data-analytics ecosystem would naturally use Seaborn and notice incorrect numeric legend formatting. |

## Dropped Strong Tasks Due To Unique Constraint

| Task | Strong candidates |
|---|---:|
| `django__django-11790` | 2 |
| `django__django-16502` | 2 |
| `pytest-dev__pytest-7571` | 3 |
| `sphinx-doc__sphinx-10614` | 2 |
| `django__django-14534` | 2 |
| `django__django-11880` | 2 |
| `django__django-12155` | 2 |
| `django__django-14608` | 2 |
| `sphinx-doc__sphinx-8265` | 1 |
| `django__django-11087` | 1 |
| `django__django-10097` | 2 |
| `sphinx-doc__sphinx-9229` | 1 |
| `django__django-13512` | 2 |
| `django__django-13933` | 1 |
| `django__django-16139` | 2 |
| `django__django-15863` | 2 |
| `django__django-14539` | 2 |
| `django__django-15525` | 1 |
| `sphinx-doc__sphinx-10673` | 1 |
| `pytest-dev__pytest-7490` | 3 |
| `django__django-16612` | 2 |
| `pytest-dev__pytest-7205` | 3 |
| `django__django-12406` | 2 |
| `sphinx-doc__sphinx-7440` | 1 |
| `django__django-12276` | 2 |
| `sphinx-doc__sphinx-8056` | 3 |
| `sphinx-doc__sphinx-8120` | 1 |
| `django__django-14771` | 3 |
| `django__django-16667` | 2 |
| `django__django-13297` | 2 |
| `sympy__sympy-19040` | 2 |
| `django__django-11138` | 2 |
| `django__django-15916` | 2 |
| `psf__requests-6028` | 2 |
| `django__django-11433` | 2 |
| `django__django-13315` | 2 |
| `django__django-16899` | 2 |
| `scikit-learn__scikit-learn-10844` | 3 |
| `sphinx-doc__sphinx-11445` | 3 |
| `django__django-14349` | 2 |
| `django__django-16493` | 2 |
| `django__django-16569` | 2 |
| `sphinx-doc__sphinx-9658` | 1 |
| `astropy__astropy-13453` | 2 |
| `django__django-13810` | 2 |
| `sphinx-doc__sphinx-9281` | 2 |
| `django__django-12713` | 2 |
| `django__django-13158` | 2 |
| `django__django-16333` | 2 |
| `matplotlib__matplotlib-26291` | 4 |
| `scikit-learn__scikit-learn-25931` | 3 |
| `django__django-16631` | 2 |
| `matplotlib__matplotlib-20676` | 2 |
| `scikit-learn__scikit-learn-12682` | 3 |
| `sphinx-doc__sphinx-10466` | 1 |
| `sphinx-doc__sphinx-9230` | 2 |
| `django__django-11276` | 2 |
| `django__django-16454` | 3 |
| `scikit-learn__scikit-learn-14710` | 2 |
| `django__django-12193` | 2 |
| `django__django-12965` | 1 |
| `django__django-14034` | 2 |
| `pytest-dev__pytest-7521` | 2 |
| `scikit-learn__scikit-learn-9288` | 3 |
| `sphinx-doc__sphinx-9591` | 2 |
| `sympy__sympy-16766` | 2 |
| `django__django-14725` | 2 |
| `pydata__xarray-4629` | 3 |
| `sphinx-doc__sphinx-7985` | 2 |
| `django__django-15851` | 4 |
| `django__django-15957` | 2 |
| `django__django-16642` | 2 |
| `matplotlib__matplotlib-25479` | 2 |
| `django__django-11206` | 2 |
| `django__django-14631` | 2 |
| `django__django-14053` | 2 |
| `sphinx-doc__sphinx-8621` | 2 |
| `sphinx-doc__sphinx-9258` | 2 |
| `sphinx-doc__sphinx-9711` | 1 |
| `pytest-dev__pytest-8399` | 2 |
| `sphinx-doc__sphinx-7889` | 2 |
| `sphinx-doc__sphinx-8475` | 3 |
| `sphinx-doc__sphinx-8721` | 2 |
| `sympy__sympy-16792` | 4 |
| `sympy__sympy-20154` | 1 |
| `django__django-15741` | 2 |
| `django__django-11532` | 2 |
| `django__django-12262` | 2 |
| `django__django-12419` | 1 |
| `django__django-13410` | 2 |
| `sphinx-doc__sphinx-10449` | 2 |
| `django__django-11848` | 2 |
| `django__django-14493` | 2 |
| `django__django-15375` | 2 |
| `matplotlib__matplotlib-24637` | 2 |
| `sympy__sympy-13852` | 1 |
| `sympy__sympy-17655` | 2 |
| `sympy__sympy-22914` | 2 |
| `django__django-11749` | 2 |
| `django__django-13807` | 2 |
| ... | 250 more |
