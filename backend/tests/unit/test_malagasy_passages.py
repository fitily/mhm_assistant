from app.domain.retrieval import malagasy

# Extrait réel du manuel (page 83) : chaque paragraphe anglais est suivi de sa version malagasy entre parenthèses.
PAGE_83 = """5 Pediatric service – Inpatient NeoNatal
5.3.44 Infopaper for parents before dismissal
Dear Parents,
(Ho an’ny Ray aman-dreny)

Your baby has been born premature and has spent the first days of its life in our
intensive care. Now, the time was coming that we see no more need for the medical support.
(Teraka tsy tonga volana ny zanakao ka nandany ny voalohan’ny androm -
piainanay tato amin’ny trano fameloman’aina sy tato amin’ny trano fanaraha-
maso ny fahasalaman’ny zaza. Ankehitriny dia tonga ny fotoana tsy ila ina
fanohanana ara-pahasalamana firy intsony)

You can never forget that your baby is more fragile than the baby that is born at the normal time.
(Tsy azonao adinona fa ny zanakao dia marefo kokoa noho ny zazakely teraka
tamin’ny fotoana ara-dalàna. Manoro anao izahay mba hanaraka tsara ireto amin’ny fomba tena matotra
indrindra: )

1. Please always come back for all check-ups because we want to follow your baby’s health.
(1. Miverena foana amin’ny fanaraha-maso rehetra satria tianay arahina ny
fahasalaman’ny zanakao ary mila mahita mialoha izahay rehefa misy zavatra tsy mety)
"""
QUESTION = "Inona no tokony hataon'ny Ray aman-dreny rehefa teraka tsy tonga volana ny zanany?"


def test_only_the_malagasy_paragraphs_in_parentheses_are_kept_in_document_order():
    blocks = malagasy.malagasy_blocks(PAGE_83)

    assert len(blocks) == 3  # « (Ho an'ny Ray aman-dreny) » est trop court ; l'anglais n'est pas repris
    assert blocks[0].startswith("Teraka tsy tonga volana ny zanakao")
    assert blocks[2].startswith("1. Miverena foana")
    assert not any("Your baby" in block or "Please always" in block for block in blocks)


def test_words_split_at_the_end_of_a_line_are_rejoined():
    blocks = malagasy.malagasy_blocks(PAGE_83)

    assert "androm-piainanay" in blocks[0]
    assert "fanaraha-maso" in blocks[0]
    assert "\n" not in "".join(blocks)


def test_excerpt_keeps_every_paragraph_when_it_fits_and_drops_the_least_relevant_first_when_it_does_not():
    full = malagasy.malagasy_excerpt(PAGE_83, QUESTION)
    short = malagasy.malagasy_excerpt(PAGE_83, QUESTION, limit=330)

    assert full.count("\n\n") == 2
    assert "Teraka tsy tonga volana" in short and "Miverena foana" not in short  # le plus proche de la question


def test_text_without_malagasy_gives_nothing():
    assert malagasy.malagasy_blocks("A purely English page (with some parentheses in it, as usual).") == []
    assert malagasy.malagasy_excerpt("Only English text here.", QUESTION) == ""


def test_answer_from_context_keeps_malagasy_excerpts_once():
    context = ("EXTRAITS :\n[qc.pdf - page 83]\nTsy azonao adinona fa ny zanakao dia marefo kokoa noho ny zazakely.\n"
               "\n---\n[qc.pdf - page 84]\nTsy azonao adinona fa ny zanakao dia marefo kokoa noho ny zazakely.\n"
               "\n---\n[qc.pdf - page 5]\nPlease always come back for all check-ups.\n")

    assert malagasy.answer_from_context(context) == "Tsy azonao adinona fa ny zanakao dia marefo kokoa noho ny zazakely."
    assert malagasy.answer_from_context("EXTRAITS :\n[qc.pdf - page 5]\nAn English passage about babies.\n") == ""
