# Code and data for "How Much of Code-Based Rug Pull Detection Survives Clone and Time Controls? Evidence from Ethereum Tokens"

This repository contains the analysis code and the derived data files behind the tables in the manuscript (under review). It measures how much the reported performance of a source-code-only rug pull classifier changes when structural clones are kept in the same cross-validation fold, when the test period is later than the training period, and when the labels are checked against on-chain evidence.

**Scope.** The models are used only as measurement instruments. No claim is made that they are good detectors, and no AI model is used as a detection model.

## Repository layout

```
code/      analysis pipeline (Python)        -> Tables 1-5
onchain/   Etherscan evidence collection     -> data/sonuclar_v2.csv (input of Tables 4-5)
data/      derived data files
requirements.txt, LICENSE
```

| File | Content |
|---|---|
| `data/matched_tokens.csv` | The 10,035 matched tokens: `pair` (Uniswap V2 pair), `token` and `source_path` (file in the source repository below). **No labels**: the original labels are not redistributed. |
| `data/sonuclar_v2.csv` | On-chain evidence for 180 sampled tokens (semicolon-separated): purchases, sales, peak and final WETH reserve, largest withdrawal share, the withdrawal transaction, its signer and whether the signer is the token creator. Column names are in Turkish; the values are as collected. |

Dataset labels are joined locally by `code/build_inputs.py` from the label repository (see below); the join reproduces the 8,686 rug pull and 1,349 other labels of the paper.

## External inputs (not included)

| Input | Source | Used for |
|---|---|---|
| Labels and pair creation times | `https://github.com/kangmyoungseok/RugPull-Prediction-AI` (files `Dataset_v1.9.csv` for labels, `1. Labeling/Pairs_v2.1.csv` for creation times) | dataset labels; temporal split |
| Verified Solidity source code | `https://github.com/tintinweb/smart-contract-sanctuary-ethereum` (folder `contracts/mainnet`) | model input |

Please cite and consult these repositories for their terms of use. Please cite and consult these repositories for their terms of use.
The label repository did not contain a licence file when accessed in December 2026; its maintainer was contacted and had not replied by the time of submission. For this reason no labels are redistributed here.

## Reproducing the results

```bash
pip install -r requirements.txt
cd code
git clone --depth 1 https://github.com/kangmyoungseok/RugPull-Prediction-AI
git clone --depth 1 https://github.com/tintinweb/smart-contract-sanctuary-ethereum s

python build_inputs.py               # joins the dataset labels locally (not redistributed here)
python prep.py                       # cleaning, structural groups; prints duplication statistics; writes prep.pkl
for f in 0 1 2 3 4; do
  python fold.py random $f           # stratified 5-fold CV
  python fold.py grouped $f          # 5-fold CV, each structural group in one fold
done
python fold.py temporal 0            # earliest 80% for training, latest 20% for testing
python agg.py                        # Table 2 (ROC-AUC; grouped intervals)
python temporal_ci.py                # Table 2 (intervals of the two temporal designs)
python full.py                       # Table 3 and group-size statistics
python rule.py                       # Table 4 (rule-based check)
python sens.py                       # Table 5 and paired differences
```

Run all commands from `code/`. The scripts write intermediate and generated files (`prep.pkl`, `o_*.pkl`, `eslesen_tokenlar.csv`, `cevap_anahtari.csv`) to the working directory; `.gitignore` excludes them. On one CPU core the folds take about ten minutes in total. The Sanctuary repository is large; only `contracts/mainnet` is read.

### Where each result comes from

| Paper | Script | Check value |
|---|---|---|
| Table 1 (duplication) | `prep.py`, `full.py` | 8,351 unique sources; 2,319 structural groups; 3,058 contracts in the ten largest groups; 184 mixed-label groups |
| Table 2 (ROC-AUC by design) | `fold.py`, `agg.py`, `temporal_ci.py` | logistic regression: 0.881 / 0.850 / 0.800 / 0.728 |
| Table 3 (AP, MCC, sensitivity, specificity) | `full.py` | random, logistic regression: 0.480 / 0.444 / 0.746 / 0.869 |
| Table 4 (rule check) | `rule.py` | rule A: 79 and 29; rule B: 0 and 32; undecided: 14 and 26 |
| Table 5 (140 decided cases) | `sens.py` | 0.827 / 0.743 (logistic regression); paired differences with 95% intervals |
| Figure 1 | - | plots the values of Table 2; no separate script |

Expected output of `sens.py` for the paired differences (dataset-label AUC minus rule-label AUC, 95% interval, 2,000 resamples of tokens): logistic regression 0.084 [0.012, 0.160], random forest 0.112 [0.040, 0.189], gradient boosting 0.093 [0.020, 0.166].

## Method summary

Comments are removed, string literals and addresses are replaced by placeholders, and identifiers are kept. TF-IDF weights of unigrams and bigrams (minimum document frequency 5, at most 10,000 terms, sublinear term frequency) are fitted on training data only. Three classifiers with balanced class weights are compared: L2-regularised logistic regression, random forest (80 trees) and histogram gradient boosting on an 80-component truncated SVD. Structural clones are found by hashing the token sequence after identifiers and numbers are replaced by placeholders. Hyperparameters are fixed and not tuned. Random seeds are fixed in the scripts (`random_state=1`), so the fold assignment is a single fixed draw.

## Collecting the on-chain evidence (`onchain/`)

`zincir_kontrol_duzeltilmis.py` reads the Uniswap V2 pair history of the 200 sampled tokens through the Etherscan API v2 and reports evidence (largest liquidity withdrawal, its transaction, the token creator). It does not decide whether a token is a rug pull. `signer_check.py` (Google Colab) adds the signer of the largest withdrawal and the creator comparison, producing `sonuclar_v2.csv`. `colab_onchain.ipynb` is the Colab wrapper used to run the collector. Data were obtained for 180 of the 200 tokens; requests for the other 20 did not complete.

An Etherscan API key is required. **No key is stored in this repository**: the scripts ask for it when they run and do not write it to disk. Etherscan data change as new blocks arrive, so a new run can differ from the archived `sonuclar_v2.csv`.

## Notes

- `build_inputs.py` was added for this repository so that labels need not be redistributed. `prep.py`, `fold.py`, `agg.py`, `full.py`, `rule.py` and `sens.py` are the working scripts of the analysis; only file paths were changed to make them run from this layout. `metrics.py` contains the metric function that `agg.py` previously imported from a larger experiment file.
- `temporal_ci.py` documents how the intervals of the two temporal designs are computed (resampling of structural groups in the test set). Because it draws a different random stream, its endpoints can differ from Table 2 by about 0.01.
- `rule.py` also writes `elle_bakilacaklar.xlsx` and `kural_sonuclari.csv` to the working directory; these are working files for manual review and are not part of the reported tables.
- The code was developed with AI assistance, as described in Section 4.3 of the paper. The authors ran the code and verified the results.

## Citation

Erdoğdu, A., & Yılmazcan, O. (2026). How much of code-based rug pull detection survives clone and time controls? Evidence from Ethereum tokens. Manuscript under review.

## License

Code: MIT (see `LICENSE`). The external data sources keep their own terms.

