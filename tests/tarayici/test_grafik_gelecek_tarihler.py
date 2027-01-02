"""G-2347: son mumun sağındaki boş alanda da zaman ekseni tarih yazar."""

# Zaman ekseni tuvalinin [from, to] aralığında (sol 0, sağ 1) yazı pikseli olan sütun sayısı.
LABELS = """([from, to]) => {
  const canvases = [...document.querySelectorAll('#grafik canvas')].filter((c) => c.clientHeight > 15 && c.clientHeight < 45 && c.clientWidth > 300);
  let columns = 0;
  for (const canvas of canvases) {
    const left = Math.round(canvas.width * from);
    const width = Math.round(canvas.width * (to - from));
    const { data } = canvas.getContext('2d').getImageData(left, 4, width, canvas.height - 6);
    for (let x = 0; x < width; x += 1) {
      for (let y = 0; y < canvas.height - 6; y += 1) {
        const at = (y * width + x) * 4;
        if (data[at + 3] > 150 && data[at] > 90) { columns += 1; break; }
      }
    }
  }
  return columns;
}"""


def drag_left(app, distance):
    box = app.page.locator("#grafik").bounding_box()
    app.page.mouse.move(box["x"] + box["width"] * 0.8, box["y"] + 200)
    app.page.mouse.down()
    app.page.mouse.move(box["x"] + box["width"] * 0.8 - distance, box["y"] + 200, steps=6)
    app.page.mouse.up()


def test_dates_are_written_after_the_last_candle(app):
    app.open("#THYAO.IS/1d")
    drag_left(app, 600)  # son mum ekranın ortasının soluna gelir
    app.page.wait_for_function(f"(range) => ({LABELS})(range) > 15", arg=[0.6, 0.98], timeout=5_000)
    for timeframe, label in (("1w", "1H"), ("1mo", "1A"), ("1h", "1s")):
        app.page.goto(app.base_url + f"#THYAO.IS/{timeframe}")
        app.wait_for_legend(label)
        drag_left(app, 600)
        app.page.wait_for_function(f"(range) => ({LABELS})(range) > 15", arg=[0.6, 0.98], timeout=5_000)
    assert app.problems == []


def test_changing_the_timeframe_with_the_mouse_on_the_chart_keeps_it_working(app):
    """G-2354: mum sırası haritası mumlardan sonra yenilenince, aradaki imleç olayı hata verip yüklemeyi yarıda kesiyordu."""
    app.open("#THYAO.IS/1d")
    drag_left(app, 600)  # imlecin altı boş alan: okunan, son mumdur
    box = app.page.locator("#grafik").bounding_box()
    app.page.mouse.move(box["x"] + box["width"] * 0.9, box["y"] + 200)
    for timeframe, label in (("1mo", "1A"), ("1d", "1G"), ("1w", "1H")):
        with app.page.expect_response(lambda r: "/api/candles" in r.url):
            app.page.goto(app.base_url + f"#THYAO.IS/{timeframe}")
        for step in range(8):
            app.page.mouse.move(box["x"] + box["width"] * 0.9 - step * 20, box["y"] + 200)
        app.wait_for_legend(label)
    assert app.problems == []
