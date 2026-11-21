# Gera 5000 amostras da rede bayesiana Link (repositório do bnlearn),
# como no artigo do Fast-BNS (Tabela III usa 5000 amostras).
# Uso, na pasta que contém link.bif:   Rscript gerar_link.R
# Saídas:
#   link_s5000_nomes.csv  estados pelo nome, como no link.bif
#   link_s5000.csv        estados codificados como 0, 1, 2, ... (para o GPUCSL)

if (!requireNamespace("bnlearn", quietly = TRUE))
  install.packages("bnlearn", repos = "https://cloud.r-project.org")
library(bnlearn)

bn <- read.bif("link.bif")
set.seed(42)
d <- rbn(bn, n = 5000)

write.csv(d, "link_s5000_nomes.csv", row.names = FALSE, quote = FALSE)
d[] <- lapply(d, function(x) as.integer(x) - 1L)
write.csv(d, "link_s5000.csv", row.names = FALSE, quote = FALSE)

cat("ok:", ncol(d), "variáveis,", nrow(d), "amostras\n")
