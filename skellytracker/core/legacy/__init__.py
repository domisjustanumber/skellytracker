"""The older `Tracker` and all the code that only it uses. It is a reference to the first design, and it goes when nothing needs it.

Code outside this folder does not import from it, except the few places that `tests/test_layout.py` names.
Two things need it today: DeepLabCut models, and the board detection of FreeMoCap, which runs through a `Tracker`.
"""
