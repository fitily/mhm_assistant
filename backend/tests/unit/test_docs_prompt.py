from app.domain import prompts


def _prompt(language="Malagasy"):
    return prompts.render(
        "docs", history="", context="EXTRAITS :\n[guide.pdf - page 84]\nAza mahandro sakafo iray efitra.\n",
        question="Inona no tokony hataon'ny Ray aman-dreny?", language=language,
        research_guidance="Give a complete but concise answer, using only the excerpts.")


def test_docs_prompt_is_filled_and_keeps_the_excerpts_and_question():
    prompt = _prompt()

    assert "{" not in prompt and "}" not in prompt
    assert "Aza mahandro sakafo iray efitra." in prompt
    assert prompt.rstrip().endswith("Answer:")
    assert "Question: Inona no tokony hataon'ny Ray aman-dreny?" in prompt


def test_docs_prompt_demands_fidelity_and_malagasy_excerpts():
    prompt = _prompt()

    assert "Answer only in Malagasy" in prompt
    assert "Do not add advice, recommendations" in prompt
    assert "never ignore a Malagasy excerpt" in prompt
    assert "reuse its sentences and terms" in prompt


def test_docs_prompt_refuses_to_transpose_between_patient_groups():
    assert "never transpose it" in _prompt()


def test_docs_prompt_is_not_specific_to_scientific_studies():
    prompt = _prompt("English").lower()

    assert "scientific study" not in prompt
    assert "transmission knowledge" not in prompt
