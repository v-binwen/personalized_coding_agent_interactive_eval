# SWE-bench Verified Candidate Cases

Static selector over downloaded raw SWE-bench Verified tasks. This does not run Docker.

- Source root: `src/harbor/swebench-verified-raw/swe-bench-verified`
- Total tasks scanned: `500`
- Score = feasibility score + UX-gap potential score.
- Infra risk is shown for laptop validation planning; it is not used to reject research-worthy tasks.
- Oracle solution patch size is not used.

## Top 30

| Rank | Task | Repo | Score | UX gap | Feas. | Infra risk | Issue | Why suitable |
|---:|---|---|---:|---:|---:|---:|---|---|
| 1 | `django__django-16502` | `django` | 83 | 48 | 35 | 2 | After #26052 runserver returns response body for HTTP HEAD requests Description For compliance with RFC 2616, section 4.3, response bodies must not be returned for HEAD requests. In #26052, the stripping of the response... | UX-gap signal: error message; UX-gap signal: html; UX-gap signal: config; UX-gap signal: no longer |
| 2 | `sympy__sympy-21930` | `sympy` | 80 | 44 | 36 | 2 | Issues with Latex printing output in second quantization module There are Latex rendering problems within the "secondquant" module, as it does not correctly interpret double superscripts containing the "dagger" command w... | UX-gap signal: display; UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: latex |
| 3 | `django__django-11790` | `django` | 78 | 38 | 40 | 2 | AuthenticationForm's username field doesn't set maxlength HTML attribute. Description AuthenticationForm's username field doesn't render with maxlength HTML attribute anymore. Regression introduced in #27515 and 5ceaf146... | UX-gap signal: render; UX-gap signal: html; UX-gap signal: field; UX-gap signal: attribute |
| 4 | `django__django-16612` | `django` | 78 | 44 | 34 | 2 | AdminSite.catch_all_view() drops query string in redirects Description #31747 introduced AdminSite.catch_all_view(). However, in the process it broke the ability to redirect with settings.APPEND_SLASH = True when there a... | UX-gap signal: redirect; UX-gap signal: query string; UX-gap signal: url; UX-gap signal: does not |
| 5 | `django__django-14534` | `django` | 73 | 44 | 29 | 2 | BoundWidget.id_for_label ignores id set by ChoiceWidget.options Description If you look at the implementation of BoundField.subwidgets class BoundField: ... def subwidgets(self): id_ = self.field.widget.attrs.get('id') o... | UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: format; UX-gap signal: form |
| 6 | `django__django-13109` | `django` | 71 | 42 | 29 | 2 | ForeignKey.validate() should validate using the base manager. Description ForeignKey.validate() should validate using the base manager instead of the default manager. Consider the models: class ArticleManager(models.Mana... | UX-gap signal: error message; UX-gap signal: form; UX-gap signal: field; UX-gap signal: validation |
| 7 | `django__django-13741` | `django` | 71 | 37 | 34 | 2 | Set disabled prop on ReadOnlyPasswordHashField Description Currently the django.contrib.auth.forms.UserChangeForm defines a clean_password method that returns the initial password value to prevent (accidental) changes to... | UX-gap signal: display; UX-gap signal: html; UX-gap signal: form; UX-gap signal: field |
| 8 | `django__django-14608` | `django` | 71 | 37 | 34 | 2 | Add `nonform` CSS class for non form errors in FormSets Description (last modified by Ties Jan Hefting) Forms add the nonfield CSS class for non field errors in ErrorList instances. This is documented in a section on ​re... | UX-gap signal: error message; UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: form |
| 9 | `django__django-15525` | `django` | 69 | 46 | 23 | 6 | loaddata fails on non-default database when natural keys uses foreign keys. Description (last modified by François Granade) I've got a one-to-many relationship between two models Book and Author, that define a natural ke... | UX-gap signal: format; UX-gap signal: form; UX-gap signal: field; UX-gap signal: exception |
| 10 | `django__django-11206` | `django` | 68 | 28 | 40 | 2 | utils.numberformat.format renders small decimals in exponential notation. Description When using utils.number_format with decimal_pos, extremely small numbers get displayed using exponential notation. >>> from django.uti... | UX-gap signal: display; UX-gap signal: render; UX-gap signal: format; UX-gap signal: form |
| 11 | `django__django-12155` | `django` | 68 | 28 | 40 | 2 | docutils reports an error rendering view docstring when the first line is not empty Description Currently admindoc works correctly only with docstrings where the first line is empty, and all Django docstrings are formatt... | UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: format; UX-gap signal: form |
| 12 | `django__django-16899` | `django` | 68 | 28 | 40 | 2 | ModelAdmin: Error message for readonly_fields's check does not include the field name Description When subclassing a ModelAdmin, the current error message for the readonly_fields would indicate the index of the value at... | UX-gap signal: error message; UX-gap signal: field; UX-gap signal: attribute; UX-gap signal: does not |
| 13 | `django__django-11880` | `django` | 67 | 33 | 34 | 2 | Form Field’s __deepcopy__ does not (deep)copy the error messages. Description The __deepcopy__ method defined for the formfields (​https://github.com/django/django/blob/146086f219d01dbb1cd8c089b5a5667e396e1cc4/django/for... | UX-gap signal: error message; UX-gap signal: form; UX-gap signal: field; UX-gap signal: does not |
| 14 | `sympy__sympy-20916` | `sympy` | 67 | 31 | 36 | 2 | pprint unicode does not format subscripts on Greek letters Good: [ -t₀⋅w₀ -t₁⋅w₀ -t₂⋅w₀] Bad: [ -t₀⋅ω0 -t₁⋅ω0 -t₂⋅ω0] | UX-gap signal: unicode; UX-gap signal: pprint; UX-gap signal: format; UX-gap signal: form |
| 15 | `django__django-11551` | `django` | 66 | 54 | 12 | 2 | admin.E108 is raised on fields accessible only via instance. Description (last modified by ajcsimons) As part of startup django validates the ModelAdmin's list_display list/tuple for correctness (django.admin.contrib.che... | UX-gap signal: display; UX-gap signal: form; UX-gap signal: field; UX-gap signal: attribute |
| 16 | `django__django-15863` | `django` | 66 | 26 | 40 | 2 | Filter floatformat drops precision in decimal numbers Description I discovered that floatformat template filter may drop precision when used for Decimal numbers. MWE: from decimal import Decimal from django import setup... | UX-gap signal: render; UX-gap signal: config; UX-gap signal: drops; UX-gap signal: incorrect |
| 17 | `django__django-14539` | `django` | 65 | 25 | 40 | 2 | urlize() does not handle html escaped string and trailing punctuation correctly Description Example: urlize('Search for google.com/?q=1&lt! and see.') # expected output 'Search for <a href="http://google.com/?q=1%3C">goo... | UX-gap signal: html; UX-gap signal: url; UX-gap signal: does not; UX-gap signal: expected |
| 18 | `django__django-15741` | `django` | 65 | 25 | 40 | 2 | django.utils.formats.get_format should allow lazy parameter Description Commit [659d2421c7adb] (fixing #20296) triggered a regression when the date template filter (possibly others are affected too) receives a lazy strin... | UX-gap signal: format; UX-gap signal: form; UX-gap signal: attribute; UX-gap signal: regression |
| 19 | `sympy__sympy-16766` | `sympy` | 64 | 28 | 36 | 2 | PythonCodePrinter doesn't support Indexed I use `lambdify()` to generate some functions and save the code for further use. But the generated code for `Indexed` operation has some warnings which can be confirmed by follow... | UX-gap signal: warning; UX-gap signal: format; UX-gap signal: form; UX-gap signal: doesn't |
| 20 | `django__django-11848` | `django` | 63 | 23 | 40 | 2 | django.utils.http.parse_http_date two digit year check is incorrect Description (last modified by Ad Timmering) RFC 850 does not mention this, but in RFC 7231 (and there's something similar in RFC 2822), there's the foll... | UX-gap signal: format; UX-gap signal: form; UX-gap signal: does not; UX-gap signal: incorrect |
| 21 | `pytest-dev__pytest-7571` | `pytest-dev` | 63 | 29 | 34 | 2 | caplog fixture doesn't restore log level after test From the documentation at https://docs.pytest.org/en/6.0.0/logging.html#caplog-fixture, "The log levels set are restored automatically at the end of the test". It used... | UX-gap signal: html; UX-gap signal: logging; UX-gap signal: fixture; UX-gap signal: doesn't |
| 22 | `sphinx-doc__sphinx-8269` | `sphinx-doc` | 62 | 34 | 28 | 12 | Linkcheck should report HTTP errors instead of Anchor not found **Describe the bug** The `linkcheck` command always reports that it was unable to find the anchor when [`linkcheck_anchors`](https://www.sphinx-doc.org/en/m... | UX-gap signal: html; UX-gap signal: url; UX-gap signal: config; UX-gap signal: does not |
| 23 | `django__django-12406` | `django` | 61 | 27 | 34 | 2 | ModelForm RadioSelect widget for foreign keys should not present a blank option if blank=False on the model Description Unlike the select widget, where a blank option is idiomatic even for required fields, radioselect ha... | UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: form; UX-gap signal: field |
| 24 | `django__django-13933` | `django` | 61 | 26 | 35 | 2 | ModelChoiceField does not provide value of invalid choice when raising ValidationError Description (last modified by Aaron Wiegel) Compared with ChoiceField and others, ModelChoiceField does not show the value of the inv... | UX-gap signal: error message; UX-gap signal: validation; UX-gap signal: doesn't; UX-gap signal: does not |
| 25 | `pylint-dev__pylint-4661` | `pylint-dev` | 61 | 35 | 26 | 2 | Make pylint XDG Base Directory Specification compliant I have this really annoying `.pylint.d` directory in my home folder. From what I can tell (I don't do C or C++), this directory is storing data. The problem with thi... | UX-gap signal: html; UX-gap signal: config; UX-gap signal: cache; UX-gap signal: home folder |
| 26 | `django__django-12276` | `django` | 60 | 26 | 34 | 2 | FileInput shouldn't display required attribute when initial data exists. Description (last modified by thenewguy) I think that ClearableFileInput.use_required_attribute() (​https://github.com/django/django/blob/e703b93a6... | UX-gap signal: display; UX-gap signal: html; UX-gap signal: form; UX-gap signal: attribute |
| 27 | `django__django-13512` | `django` | 60 | 20 | 40 | 10 | Admin doesn't display properly unicode chars in JSONFields. Description (last modified by ZhaoQi99) >>> import json >>> print json.dumps('中国') "\u4e2d\u56fd" json.dumps use ASCII encoding by default when serializing Chin... | UX-gap signal: display; UX-gap signal: unicode; UX-gap signal: doesn't |
| 28 | `django__django-14787` | `django` | 60 | 20 | 40 | 2 | method_decorator() should preserve wrapper assignments Description the function that is passed to the decorator is a partial object and does not have any of the attributes expected from a function i.e. __name__, __module... | UX-gap signal: attribute; UX-gap signal: exception; UX-gap signal: does not; UX-gap signal: expected |
| 29 | `sympy__sympy-15976` | `sympy` | 60 | 30 | 30 | 2 | A symbol ending with a number is made invisible when printing with MathML A variable with a number, such as x1, is made invisible when printing in a MathML format. `import sympy from sympy.printing.mathml import mathml x... | UX-gap signal: html; UX-gap signal: mathml; UX-gap signal: format; UX-gap signal: form |
| 30 | `sympy__sympy-23534` | `sympy` | 60 | 24 | 36 | 2 | Using symbols to create functions doesn't work if there is an extra layer of parentheses Sympy version == 1.10.1 Using `symbols` to create symbol-like objects like instances of `Function` as shown in the [documentation](... | UX-gap signal: html; UX-gap signal: doesn't; UX-gap signal: expected; explicit expected-vs-actual behavior |

## Balanced Shortlist

This list is better for experiment planning than the raw top-30 because it avoids selecting only Django tasks.

| Rank | Task | Repo | Score | UX gap | Feas. | Infra risk | Issue | Why suitable |
|---:|---|---|---:|---:|---:|---:|---|---|
| 1 | `django__django-16502` | `django` | 83 | 48 | 35 | 2 | After #26052 runserver returns response body for HTTP HEAD requests Description For compliance with RFC 2616, section 4.3, response bodies must not be returned for HEAD requests. In #26052, the stripping of the response... | UX-gap signal: error message; UX-gap signal: html; UX-gap signal: config; UX-gap signal: no longer |
| 2 | `sympy__sympy-21930` | `sympy` | 80 | 44 | 36 | 2 | Issues with Latex printing output in second quantization module There are Latex rendering problems within the "secondquant" module, as it does not correctly interpret double superscripts containing the "dagger" command w... | UX-gap signal: display; UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: latex |
| 3 | `django__django-11790` | `django` | 78 | 38 | 40 | 2 | AuthenticationForm's username field doesn't set maxlength HTML attribute. Description AuthenticationForm's username field doesn't render with maxlength HTML attribute anymore. Regression introduced in #27515 and 5ceaf146... | UX-gap signal: render; UX-gap signal: html; UX-gap signal: field; UX-gap signal: attribute |
| 4 | `django__django-16612` | `django` | 78 | 44 | 34 | 2 | AdminSite.catch_all_view() drops query string in redirects Description #31747 introduced AdminSite.catch_all_view(). However, in the process it broke the ability to redirect with settings.APPEND_SLASH = True when there a... | UX-gap signal: redirect; UX-gap signal: query string; UX-gap signal: url; UX-gap signal: does not |
| 5 | `django__django-14534` | `django` | 73 | 44 | 29 | 2 | BoundWidget.id_for_label ignores id set by ChoiceWidget.options Description If you look at the implementation of BoundField.subwidgets class BoundField: ... def subwidgets(self): id_ = self.field.widget.attrs.get('id') o... | UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: format; UX-gap signal: form |
| 6 | `django__django-13109` | `django` | 71 | 42 | 29 | 2 | ForeignKey.validate() should validate using the base manager. Description ForeignKey.validate() should validate using the base manager instead of the default manager. Consider the models: class ArticleManager(models.Mana... | UX-gap signal: error message; UX-gap signal: form; UX-gap signal: field; UX-gap signal: validation |
| 7 | `django__django-13741` | `django` | 71 | 37 | 34 | 2 | Set disabled prop on ReadOnlyPasswordHashField Description Currently the django.contrib.auth.forms.UserChangeForm defines a clean_password method that returns the initial password value to prevent (accidental) changes to... | UX-gap signal: display; UX-gap signal: html; UX-gap signal: form; UX-gap signal: field |
| 8 | `django__django-14608` | `django` | 71 | 37 | 34 | 2 | Add `nonform` CSS class for non form errors in FormSets Description (last modified by Ties Jan Hefting) Forms add the nonfield CSS class for non field errors in ErrorList instances. This is documented in a section on ​re... | UX-gap signal: error message; UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: form |
| 9 | `django__django-15525` | `django` | 69 | 46 | 23 | 6 | loaddata fails on non-default database when natural keys uses foreign keys. Description (last modified by François Granade) I've got a one-to-many relationship between two models Book and Author, that define a natural ke... | UX-gap signal: format; UX-gap signal: form; UX-gap signal: field; UX-gap signal: exception |
| 10 | `django__django-11206` | `django` | 68 | 28 | 40 | 2 | utils.numberformat.format renders small decimals in exponential notation. Description When using utils.number_format with decimal_pos, extremely small numbers get displayed using exponential notation. >>> from django.uti... | UX-gap signal: display; UX-gap signal: render; UX-gap signal: format; UX-gap signal: form |
| 11 | `django__django-12155` | `django` | 68 | 28 | 40 | 2 | docutils reports an error rendering view docstring when the first line is not empty Description Currently admindoc works correctly only with docstrings where the first line is empty, and all Django docstrings are formatt... | UX-gap signal: render; UX-gap signal: rendering; UX-gap signal: format; UX-gap signal: form |
| 12 | `sympy__sympy-20916` | `sympy` | 67 | 31 | 36 | 2 | pprint unicode does not format subscripts on Greek letters Good: [ -t₀⋅w₀ -t₁⋅w₀ -t₂⋅w₀] Bad: [ -t₀⋅ω0 -t₁⋅ω0 -t₂⋅ω0] | UX-gap signal: unicode; UX-gap signal: pprint; UX-gap signal: format; UX-gap signal: form |
| 13 | `sympy__sympy-16766` | `sympy` | 64 | 28 | 36 | 2 | PythonCodePrinter doesn't support Indexed I use `lambdify()` to generate some functions and save the code for further use. But the generated code for `Indexed` operation has some warnings which can be confirmed by follow... | UX-gap signal: warning; UX-gap signal: format; UX-gap signal: form; UX-gap signal: doesn't |
| 14 | `pytest-dev__pytest-7571` | `pytest-dev` | 63 | 29 | 34 | 2 | caplog fixture doesn't restore log level after test From the documentation at https://docs.pytest.org/en/6.0.0/logging.html#caplog-fixture, "The log levels set are restored automatically at the end of the test". It used... | UX-gap signal: html; UX-gap signal: logging; UX-gap signal: fixture; UX-gap signal: doesn't |
| 15 | `sphinx-doc__sphinx-8269` | `sphinx-doc` | 62 | 34 | 28 | 12 | Linkcheck should report HTTP errors instead of Anchor not found **Describe the bug** The `linkcheck` command always reports that it was unable to find the anchor when [`linkcheck_anchors`](https://www.sphinx-doc.org/en/m... | UX-gap signal: html; UX-gap signal: url; UX-gap signal: config; UX-gap signal: does not |
| 16 | `pylint-dev__pylint-4661` | `pylint-dev` | 61 | 35 | 26 | 2 | Make pylint XDG Base Directory Specification compliant I have this really annoying `.pylint.d` directory in my home folder. From what I can tell (I don't do C or C++), this directory is storing data. The problem with thi... | UX-gap signal: html; UX-gap signal: config; UX-gap signal: cache; UX-gap signal: home folder |
| 17 | `sympy__sympy-15976` | `sympy` | 60 | 30 | 30 | 2 | A symbol ending with a number is made invisible when printing with MathML A variable with a number, such as x1, is made invisible when printing in a MathML format. `import sympy from sympy.printing.mathml import mathml x... | UX-gap signal: html; UX-gap signal: mathml; UX-gap signal: format; UX-gap signal: form |
| 18 | `sympy__sympy-23534` | `sympy` | 60 | 24 | 36 | 2 | Using symbols to create functions doesn't work if there is an extra layer of parentheses Sympy version == 1.10.1 Using `symbols` to create symbol-like objects like instances of `Function` as shown in the [documentation](... | UX-gap signal: html; UX-gap signal: doesn't; UX-gap signal: expected; explicit expected-vs-actual behavior |
| 19 | `sphinx-doc__sphinx-10323` | `sphinx-doc` | 59 | 42 | 17 | 7 | Use of literalinclude prepend results in incorrect indent formatting for code eamples ### Describe the bug Cannot determine a mechanism to use literalinclude directive with `prepend` or `append` to match code example ind... | UX-gap signal: warning; UX-gap signal: format; UX-gap signal: form; UX-gap signal: config |
| 20 | `pytest-dev__pytest-7205` | `pytest-dev` | 57 | 34 | 23 | 2 | BytesWarning when using --setup-show with bytes parameter With Python 3.8.2, pytest 5.4.1 (or latest master; stacktraces are from there) and this file: ```python import pytest @pytest.mark.parametrize('data', [b'Hello Wo... | UX-gap signal: format; UX-gap signal: form; UX-gap signal: fixture; UX-gap signal: config |
| 21 | `scikit-learn__scikit-learn-15100` | `scikit-learn` | 57 | 37 | 20 | 5 | strip_accents_unicode fails to strip accents from strings that are already in NFKD form <!-- If your issue is a usage question, submit it here instead: - StackOverflow with the scikit-learn tag: https://stackoverflow.com... | UX-gap signal: html; UX-gap signal: unicode; UX-gap signal: form; UX-gap signal: does not |
| 22 | `sphinx-doc__sphinx-8056` | `sphinx-doc` | 57 | 34 | 23 | 2 | Render error when combining multiple input parameters in docstring **Describe the bug & Reproduce** My team is writing a function in Python, which contains 3 inputs that are similar, so we want to put them in the same li... | UX-gap signal: render; UX-gap signal: html; UX-gap signal: format; UX-gap signal: form |
| 23 | `matplotlib__matplotlib-24637` | `matplotlib` | 55 | 33 | 22 | 2 | AnnotationBbox gid not passed to renderer Hi, I'm creating matplotlib figures that contain images using AnnotationBbox (following the examples here https://matplotlib.org/stable/gallery/text_labels_and_annotations/demo_a... | UX-gap signal: render; UX-gap signal: html; UX-gap signal: format; UX-gap signal: form |
| 24 | `matplotlib__matplotlib-22871` | `matplotlib` | 54 | 32 | 22 | 2 | [Bug]: ConciseDateFormatter not showing year anywhere when plotting <12 months ### Bug summary When I plot < 1 year and January is not included in the x-axis, the year doesn't show up anywhere. This bug is different from... | UX-gap signal: format; UX-gap signal: form; UX-gap signal: doesn't; UX-gap signal: expected |
| 25 | `pytest-dev__pytest-10051` | `pytest-dev` | 52 | 23 | 29 | 2 | caplog.get_records and caplog.clear conflict # Description `caplog.get_records()` gets decoupled from actual caplog records when `caplog.clear()` is called. As a result, after `caplog.clear()` is called, `caplog.get_reco... | UX-gap signal: warning; UX-gap signal: logging; UX-gap signal: does not; reproducible user example |
| 26 | `pytest-dev__pytest-8399` | `pytest-dev` | 48 | 20 | 28 | 2 | Starting v6.2.0, unittest setUpClass fixtures are no longer "private" <!-- Thanks for submitting an issue! Quick check-list while reporting bugs: --> Minimal example: ``` import unittest class Tests(unittest.TestCase): @... | UX-gap signal: fixture; UX-gap signal: no longer; UX-gap signal: expected; reproducible user example |
| 27 | `scikit-learn__scikit-learn-10297` | `scikit-learn` | 48 | 28 | 20 | 4 | linear_model.RidgeClassifierCV's Parameter store_cv_values issue #### Description Parameter store_cv_values error on sklearn.linear_model.RidgeClassifierCV #### Steps/Code to Reproduce import numpy as np from sklearn imp... | UX-gap signal: attribute; UX-gap signal: validation; UX-gap signal: regression; UX-gap signal: expected |
| 28 | `scikit-learn__scikit-learn-13142` | `scikit-learn` | 48 | 28 | 20 | 5 | GaussianMixture predict and fit_predict disagree when n_init>1 #### Description When `n_init` is specified in GaussianMixture, the results of fit_predict(X) and predict(X) are often different. The `test_gaussian_mixture_... | UX-gap signal: exception; UX-gap signal: doesn't; UX-gap signal: does not; UX-gap signal: expected |
| 29 | `scikit-learn__scikit-learn-10908` | `scikit-learn` | 47 | 21 | 26 | 0 | CountVectorizer's get_feature_names raise not NotFittedError when the vocabulary parameter is provided If you initialize a `CounterVectorizer` and try to perform a transformation without training you will get a `NotFitte... | UX-gap signal: format; UX-gap signal: form; UX-gap signal: exception; reproducible user example |
| 30 | `psf__requests-5414` | `psf` | 43 | 29 | 14 | 0 | Getting http://.example.com raises UnicodeError Attempting to get e.g. `http://.example.com` results in a `UnicodeError`. It seems like the intention so far has been to raise `InvalidUrl` instead (see e.g. [this line](ht... | UX-gap signal: unicode; UX-gap signal: exception; UX-gap signal: url; UX-gap signal: expected |

## Laptop Validation Order

This reorders the balanced shortlist by local validation convenience after preserving the UX-oriented selection.

| Rank | Task | Repo | Local validation | Selection | Infra risk |
|---:|---|---|---:|---:|---:|
| 1 | `django__django-16502` | `django` | 81 | 83 | 2 |
| 2 | `sympy__sympy-21930` | `sympy` | 78 | 80 | 2 |
| 3 | `django__django-11790` | `django` | 76 | 78 | 2 |
| 4 | `django__django-16612` | `django` | 76 | 78 | 2 |
| 5 | `django__django-14534` | `django` | 71 | 73 | 2 |
| 6 | `django__django-13109` | `django` | 69 | 71 | 2 |
| 7 | `django__django-13741` | `django` | 69 | 71 | 2 |
| 8 | `django__django-14608` | `django` | 69 | 71 | 2 |
| 9 | `django__django-11206` | `django` | 66 | 68 | 2 |
| 10 | `django__django-12155` | `django` | 66 | 68 | 2 |
| 11 | `sympy__sympy-20916` | `sympy` | 65 | 67 | 2 |
| 12 | `django__django-15525` | `django` | 63 | 69 | 6 |
| 13 | `sympy__sympy-16766` | `sympy` | 62 | 64 | 2 |
| 14 | `pytest-dev__pytest-7571` | `pytest-dev` | 61 | 63 | 2 |
| 15 | `pylint-dev__pylint-4661` | `pylint-dev` | 59 | 61 | 2 |
| 16 | `sympy__sympy-15976` | `sympy` | 58 | 60 | 2 |
| 17 | `sympy__sympy-23534` | `sympy` | 58 | 60 | 2 |
| 18 | `pytest-dev__pytest-7205` | `pytest-dev` | 55 | 57 | 2 |
| 19 | `sphinx-doc__sphinx-8056` | `sphinx-doc` | 55 | 57 | 2 |
| 20 | `matplotlib__matplotlib-24637` | `matplotlib` | 53 | 55 | 2 |
| 21 | `matplotlib__matplotlib-22871` | `matplotlib` | 52 | 54 | 2 |
| 22 | `scikit-learn__scikit-learn-15100` | `scikit-learn` | 52 | 57 | 5 |
| 23 | `sphinx-doc__sphinx-10323` | `sphinx-doc` | 52 | 59 | 7 |
| 24 | `pytest-dev__pytest-10051` | `pytest-dev` | 50 | 52 | 2 |
| 25 | `sphinx-doc__sphinx-8269` | `sphinx-doc` | 50 | 62 | 12 |
| 26 | `scikit-learn__scikit-learn-10908` | `scikit-learn` | 47 | 47 | 0 |
| 27 | `pytest-dev__pytest-8399` | `pytest-dev` | 46 | 48 | 2 |
| 28 | `scikit-learn__scikit-learn-10297` | `scikit-learn` | 44 | 48 | 4 |
| 29 | `psf__requests-5414` | `psf` | 43 | 43 | 0 |
| 30 | `scikit-learn__scikit-learn-13142` | `scikit-learn` | 43 | 48 | 5 |

## Recommended Raw Validation Command

Run candidate cases one at a time or in small batches on a laptop:

```bash
harbor run --path src/harbor/swebench-verified-raw/swe-bench-verified/<task_id> \
  --jobs-dir data/jobs \
  --job-name swebench-raw-<task_id>-oracle-<date> \
  --n-concurrent 1 \
  --agent oracle \
  --verifier-env UV_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
  --verifier-env PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple \
  --yes
```
