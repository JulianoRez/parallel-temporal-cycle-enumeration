// .pptx para abrir no Google Slides: cada slide é a imagem da página do PDF do Beamer (16:9), com notas e texto alternativo.
const pptxgen = require("pptxgenjs");
const fs = require("fs");
const path = require("path");
const man = JSON.parse(fs.readFileSync(path.join(__dirname, "png/manifesto.json"), "utf8"));
const pres = new pptxgen();
pres.layout = "LAYOUT_16x9"; // 10 × 5,625 pol., a mesma proporção do Beamer (16 × 9 cm)
pres.title = "Contagem de ciclos temporais em CPU e GPU";
pres.author = "Juliano Rezende e Miguel Moreira";
for (const s of man) {
  const slide = pres.addSlide();
  slide.background = { color: "FFFFFF" };
  slide.addImage({ path: s.png, x: 0, y: 0, w: 10, h: 5.625, altText: s.alt });
}
pres.writeFile({ fileName: path.join(__dirname, "apresentacao_google_slides.pptx") }).then((f) => console.log("gerado:", f));
