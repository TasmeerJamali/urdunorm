"""Reviewable rule files.

This package exists only so the TSVs beside it are importable resources. Without
an ``__init__.py`` the directory is a namespace package, and
``importlib.resources.files()`` on Python 3.9 cannot resolve one: it reads
``spec.origin``, which is ``None``, and raises. Verified by running the package
on 3.9 before this file existed.
"""
