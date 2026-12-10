import pytest

from app.shopping_logic import categorize, split_quantity


@pytest.mark.parametrize("name,category", [
    ("Mjölk", "Mejeri"),
    ("Riven ost", "Mejeri"),
    ("500 g köttfärs", "Kött & fisk"),
    ("Laxfilé", "Kött & fisk"),
    ("Bananer", "Frukt & grönt"),
    ("Gul lök", "Frukt & grönt"),
    ("Pasta", "Skafferi"),
    ("Krossade tomater", "Skafferi"),
    ("Fryst spenat", "Frys"),
    ("Toapapper", "Hushåll"),
    ("Glögg", "Övrigt"),
])
def test_categorize(name, category):
    assert categorize(name) == category


@pytest.mark.parametrize("text,quantity,name", [
    ("500 g köttfärs", "500 g", "köttfärs"),
    ("2 dl grädde", "2 dl", "grädde"),
    ("1 paket lasagneplattor", "1 paket", "lasagneplattor"),
    ("3 morötter", "3", "morötter"),
    ("1,5 kg potatis", "1,5 kg", "potatis"),
    ("Salt", "", "Salt"),
])
def test_split_quantity(text, quantity, name):
    assert split_quantity(text) == (quantity, name)


def test_split_items_keeps_decimal_comma():
    """Bugg #7: "1,5 dl grädde" delades vid decimalkommat och blev två varor."""
    from app.shopping_logic import split_items
    assert split_items("1,5 dl grädde, mjölk") == ["1,5 dl grädde", "mjölk"]
    assert split_items("mjölk,bröd") == ["mjölk", "bröd"]
    assert split_items("  , ,") == []
