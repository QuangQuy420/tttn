from app.ml.colors import model_colors


def test_reference_colours_and_lens_tints_are_left_out() -> None:
    names = ["Vàng · tròng xám", "Đen · tròng nâu (tham khảo)", "Đồi mồi (tham khảo)", None, ""]
    assert model_colors(names) == ["Vàng"]


def test_plain_names_are_sorted_and_distinct() -> None:
    assert model_colors(["Đen", "Bạc", "Đen"]) == ["Bạc", "Đen"]
