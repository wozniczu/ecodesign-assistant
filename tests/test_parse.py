from ecodesign.parse import parse_act

ACT = """<html><body>
<p class="title-doc-first">ROZPORZĄDZENIE KOMISJI</p><p class="norm">Preambuła</p>
<div class="eli-subdivision">
  <p class="title-article-norm">Artykuł 1</p>
  <div class="eli-title"><p class="stitle-article-norm">Zakres</p></div>
  <div class="norm"><span class="no-parag">2. </span><div class="norm inline-element">
    <p class="norm inline-element">Nie stosuje się do:</p>
    <div class="grid-container grid-list">
      <div class="list grid-list-column-1"><span>b) </span></div>
      <div class="grid-list-column-2"><p class="norm">projektorów o 5 cd/m<span
        class="superscript">2</span>;</p></div>
    </div></div></div>
</div>
<p class="title-annex-1">ZAŁĄCZNIK II</p><p class="title-annex-2">Wymogi</p>
<p class="title-gr-seq-level-1">A. Pierwsza</p><p class="title-gr-seq-level-2">1. Limity</p>
<p class="modref">▼M1</p>
<table><tr><td><p>Tryb</p></td><td><p>Wyłączenia</p></td><td><p>Czuwania</p></td></tr>
<tr><td><p>Limit</p></td><td><p>0,30</p></td><td><p>►M1 0,50 ◄</p></td></tr></table>
<p class="norm">Wzór <img src="x"/></p>
<p class="title-gr-seq-level-1">B. Druga</p><p class="norm">Tekst</p>
</body></html>"""


def test_sections_follow_the_structure_of_the_act() -> None:
    article, limits, second = parse_act(ACT.encode(), "pl")

    assert (article.unit, article.headings) == ("Artykuł 1", ("Zakres",))
    assert article.lines == ("2. Nie stosuje się do:", "b) projektorów o 5 cd/m²;")
    assert limits.unit == "ZAŁĄCZNIK II"
    assert limits.headings == ("Wymogi", "A. Pierwsza", "1. Limity")
    assert limits.lines == (
        "Tryb | Wyłączenia | Czuwania",
        "Limit | 0,30 | 0,50",
        "Wzór [wzór lub rysunek: zobacz tekst aktu]",
    )
    assert second.headings == ("Wymogi", "B. Druga")
