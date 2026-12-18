"""Errors shared by the script pipelines. Kept apart from engine.py (the retired committee) so that importing
the default path never loads the committee."""


class BudgetExceeded(RuntimeError):
    pass
