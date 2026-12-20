"""SkillSpector's module-level budget constants, raised or restored in this process only (the installed package is untouched)."""
import importlib
import pkgutil
import re
import sys

import skillspector

BUDGET_NAME = re.compile(r"CHAR|MAX|LIMIT|DEPTH|STEPS|BYTES|BUDGET|COUNT|LOOKAHEAD")
TIME_NAME = re.compile(r"SECOND|TIMEOUT")
FACTOR = 4096


def import_all():
    for info in pkgutil.walk_packages(skillspector.__path__, "skillspector."):
        try:
            importlib.import_module(info.name)
        except Exception:
            pass


def modules():
    return [(name, module) for name, module in list(sys.modules.items()) if name.startswith("skillspector")]


def every_budget():
    budgets = {}
    for _, module in modules():
        for name, value in vars(module).items():
            if name.lstrip("_").isupper() and type(value) is int and value > 1 and BUDGET_NAME.search(name) and not TIME_NAME.search(name):
                budgets[name] = value * FACTOR
    return budgets


def originals(names):
    return {(module_name, name): getattr(module, name) for module_name, module in modules() for name in names if hasattr(module, name)}


def original_value(saved, name):
    return sorted({value for (_, saved_name), value in saved.items() if saved_name == name})


def restore(saved):
    for (module_name, name), value in saved.items():
        setattr(sys.modules[module_name], name, value)


def patch(overrides):
    patched = []
    for module_name, module in modules():
        for name, value in overrides.items():
            if hasattr(module, name):
                setattr(module, name, value)
                patched.append(f"{module_name}.{name}")
    return patched
