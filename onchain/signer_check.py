# Run in Google Colab: adds the signer of the largest withdrawal to sonuclar.csv
import pandas as pd, requests, time, getpass
from google.colab import files
name = list(files.upload())[0]
d = pd.read_csv(name, sep=";", encoding="utf-8-sig")
key = getpass.getpass("Etherscan API key: ").strip()
def signer(link):
    if not isinstance(link, str): return ""
    p = dict(chainid=1, module="proxy", action="eth_getTransactionByHash", txhash=link.split("/")[-1], apikey=key)
    for _ in range(3):
        time.sleep(0.5)
        try:
            return requests.get("https://api.etherscan.io/v2/api", params=p, timeout=30).json()["result"]["from"].lower()
        except Exception:
            time.sleep(2)
    return "HATA"
d["imzalayan"] = d["cekim_islemi"].apply(signer)
d["imzalayan_kurucu_mu"] = ["bilinmiyor" if i in ("", "HATA") else ("EVET" if i == str(k).lower() else "HAYIR")
                            for i, k in zip(d["imzalayan"], d["token_creator"])]
d.to_csv("sonuclar_v2.csv", sep=";", index=False, encoding="utf-8-sig")
files.download("sonuclar_v2.csv")
