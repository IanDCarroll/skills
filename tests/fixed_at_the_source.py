def fixed_at_the_source(adapter_test, code_path):
    """The failure message of a canary's dependency behavior test, once the dependency no longer behaves as the workaround assumes."""
    return (
        f"Fixed at the source: confirm with one full run, then make this test assert what {adapter_test} asserts, "
        f"and remove {adapter_test} and {code_path}."
    )
