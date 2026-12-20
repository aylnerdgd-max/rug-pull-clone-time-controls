# Uniswap V2 havuz gecmisini Etherscan API v2 uzerinden toplar.
# Bu program tek basina "rug pull" karari vermez; zincir uzerindeki kanitlari raporlar.

import csv
import getpass
import json
import os
import time
import urllib.parse
import urllib.request

WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
SYNC = "0x1c411e9a96e071241c2f21f7726b17ae89e3cab4c78be50e062b03a9fffbbad1"
SWAP = "0xd78ad95fa46c994b6551d0da85fc275fe613ce37657fb8d5e3d130840159d822"
BURN = "0xdccd412f0b1252819cb1fd330b93224ca42612892bb3f4f789976e6d81936496"

OUT = "sonuclar.csv"
LOG_OUT = "hatalar.txt"
PAGE_SIZE = 1000
MAX_LOG_PAGES = 200

HEAD = [
    "no", "token", "kod_isaretleri", "alis_sayisi", "satis_sayisi",
    "tepe_WETH", "son_WETH", "en_buyuk_cekim_yuzde",
    "cekim_islemi", "burn_sender", "burn_to", "token_creator",
    "burn_sender_creator_match", "not"
]

KEY = ""


def api(**params):
    params.update(chainid=1, apikey=KEY)
    url = "https://api.etherscan.io/v2/api?" + urllib.parse.urlencode(params)
    last_error = None

    for attempt in range(5):
        try:
            request = urllib.request.Request(
                url, headers={"User-Agent": "UniswapPairEvidenceCollector/1.0"}
            )
            with urllib.request.urlopen(request, timeout=40) as response:
                payload = json.loads(response.read().decode("utf-8"))

            result = payload.get("result")
            if payload.get("status") == "0":
                message = str(result or payload.get("message") or "Bilinmeyen API hatasi")
                if "no records found" in message.lower():
                    return []
                if "rate limit" in message.lower() or "max rate" in message.lower():
                    last_error = message
                    time.sleep(2 + attempt * 2)
                    continue
                raise RuntimeError(message)

            return result

        except Exception as exc:
            last_error = str(exc)
            if attempt < 4:
                time.sleep(2 + attempt * 2)

    raise RuntimeError("Etherscan API istegi basarisiz: " + str(last_error))


def all_logs(pair):
    """Pair olaylarini sayfali alir; ayni blokta 1000+ log varsa da ilerler."""
    seen = {}
    truncated = True

    for page in range(1, MAX_LOG_PAGES + 1):
        batch = api(
            module="logs",
            action="getLogs",
            address=pair,
            fromBlock=0,
            toBlock="latest",
            page=page,
            offset=PAGE_SIZE
        ) or []

        if not isinstance(batch, list):
            raise RuntimeError("Etherscan beklenmeyen log cevabi dondurdu.")

        for log in batch:
            key = (log.get("transactionHash"), log.get("logIndex"))
            seen[key] = log

        if len(batch) < PAGE_SIZE:
            truncated = False
            break

        time.sleep(0.25)

    def sort_key(log):
        return (
            int(log.get("blockNumber", "0x0"), 16),
            int(log.get("logIndex", "0x0"), 16)
        )

    return sorted(seen.values(), key=sort_key), truncated


def words(log):
    data = log.get("data", "0x")
    raw = data[2:] if data.startswith("0x") else data
    return [int(raw[i:i + 64], 16) for i in range(0, len(raw), 64) if len(raw[i:i + 64]) == 64]


def topic_address(log, index):
    topics = log.get("topics", [])
    if len(topics) <= index:
        return ""
    return "0x" + topics[index][-40:].lower()


def analyse(token, logs):
    # Uniswap V2'de token adresleri siralandigi icin WETH'nin reserve indeksi:
    weth_index = 1 if token.lower() < WETH else 0

    buys = sells = 0
    reserve = peak = previous_reserve = 0
    largest = {
        "share": 0.0,
        "tx": "",
        "sender": "",
        "to": ""
    }

    for log in logs:
        topics = log.get("topics", [])
        if not topics:
            continue

        event_topic = topics[0].lower()

        if event_topic == SYNC:
            values = words(log)
            if len(values) >= 2:
                previous_reserve = reserve
                reserve = values[weth_index]
                peak = max(peak, reserve)

        elif event_topic == SWAP:
            values = words(log)
            # Swap: amount0In, amount1In, amount0Out, amount1Out
            if len(values) >= 4:
                if values[weth_index] > 0:
                    buys += 1
                elif values[1 - weth_index] > 0:
                    sells += 1

        elif event_topic == BURN and previous_reserve > 0:
            values = words(log)
            if len(values) >= 2:
                withdrawn_weth = values[weth_index]
                share = 100.0 * withdrawn_weth / previous_reserve
                if share > largest["share"]:
                    largest = {
                        "share": share,
                        "tx": log.get("transactionHash", ""),
                        # Burn olayi topic[1] = msg.sender, topic[2] = to.
                        "sender": topic_address(log, 1),
                        "to": topic_address(log, 2)
                    }

    return (
        buys,
        sells,
        peak / 1e18,
        reserve / 1e18,
        largest
    )


def contract_creator(token):
    result = api(
        module="contract",
        action="getcontractcreation",
        contractaddresses=token
    )
    if isinstance(result, list) and result:
        return str(result[0].get("contractCreator", "")).lower()
    return ""


def one(number, token, pair, flags):
    logs, truncated = all_logs(pair)
    buys, sells, peak, last, largest = analyse(token, logs)

    creator = ""
    match = "bilinmiyor"

    try:
        creator = contract_creator(token)
        if creator and largest["sender"]:
            match = "EVET" if creator == largest["sender"] else "HAYIR"
    except Exception:
        pass

    notes = []
    if truncated:
        notes.append("log sayfasi sinirina ulasildi; veri eksik olabilir")
    if not logs:
        notes.append("havuz icin log bulunamadi")
    if not largest["tx"]:
        notes.append("Burn olayi/hesaplanabilir likidite cekimi bulunamadi")
    if largest["sender"] and largest["sender"] != creator:
        notes.append(
            "Burn sender kurucu ile ayni degil; bu, LP sahibinin kim oldugunu kanitlamaz"
        )
    if largest["sender"] and largest["sender"] == creator:
        notes.append(
            "Burn sender kurucu ile ayni; tek basina rug pull kaniti degildir"
        )

    tx_url = (
        "https://etherscan.io/tx/" + largest["tx"]
        if largest["tx"] else ""
    )

    return [
        number, token, flags, buys, sells,
        round(peak, 6), round(last, 6), round(largest["share"], 4),
        tx_url, largest["sender"], largest["to"], creator, match,
        " | ".join(notes)
    ]


def main():
    global KEY

    KEY = getpass.getpass("Etherscan API anahtari (ekranda gorunmez): ").strip()
    if not KEY:
        print("API anahtari girilmedi. Program durduruldu.")
        return

    raw_n = input("Kac token analiz edilsin? (ilk deneme 5, tam liste 200) [5]: ").strip()
    n = int(raw_n) if raw_n.isdigit() else 5
    n = max(1, min(n, len(ROWS)))

    folder = os.path.dirname(os.path.abspath(__file__))
    output_path = os.path.join(folder, OUT)
    error_path = os.path.join(folder, LOG_OUT)

    completed = set()
    if os.path.exists(output_path):
        with open(output_path, newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file, delimiter=";")
            if reader.fieldnames and "no" in reader.fieldnames:
                completed = {str(row["no"]) for row in reader}

    new_file = not os.path.exists(output_path)
    with open(
        output_path, "a", newline="",
        encoding="utf-8-sig" if new_file else "utf-8"
    ) as output:
        writer = csv.writer(output, delimiter=";")
        if new_file:
            writer.writerow(HEAD)

        for row in ROWS[:n]:
            if str(row[0]) in completed:
                continue

            try:
                result = one(*row)
                writer.writerow(result)
                output.flush()
                print(f"{row[0]}. token tamamlandi.")
            except Exception as exc:
                message = f"{row[0]} | {row[1]} | {exc}"
                with open(error_path, "a", encoding="utf-8") as error_file:
                    error_file.write(message + "\n")
                print(f"{row[0]}. token HATA: {exc}")

    print("\nIslem bitti.")
    print("Sonuc dosyasi:", output_path)
    if os.path.exists(error_path):
        print("Hata kaydi:", error_path)
    print(
        "\nUYARI: burn_sender, Uniswap Pair Burn olayindaki msg.sender'dir. "
        "Bu adres LP token sahibini kesin olarak gostermez. "
        "Rug pull karari icin tek basina kullanilamaz."
    )





ROWS = [
 (1, '0x9bedcd470351cbadfff3bd340085655bb260fdb2', '0x93154cb8556d12c0d54aab77d3ede2ea0ed42237', 'token_basma,komisyon_ayari,islem_ac_kapa'),
 (2, '0xbc604a04933de82c8ae03d46669ad0de1666f4b2', '0x4abc2f3308865a455c9a626291807977c8772c14', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (3, '0x2953b1786146c4b41861762914fa16b1899afc3d', '0xb239d022f12ec0d8a53733833ffd726e7f27dfd1', 'kara_liste,komisyon_ayari'),
 (4, '0x21831eddf19853d49c4459dded4d14d5b2498572', '0x2ad1612d227084ea62fbdc406a0556583a4aa7c4', 'token_basma,komisyon_ayari,islem_limiti'),
 (5, '0x4eda81ddba3ca02b7234891f7c6c3b74932142d9', '0x7f63c48ac736ba1b204483ee89aab48d0e9d0a9e', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (6, '0x601486a26cc7a7a5036afddc75d1089bf4492e02', '0xb62c66de4f911b5e2c1c4e83a3c9b9112694120c', 'token_basma'),
 (7, '0x8837d289f8acff923382f6047bbf18e4c903feaf', '0x061b68010ea85d085d18ddd9c5987f2a6561daef', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (8, '0xfd7601eee2cc4bb8991f9d16e630eabb856aa6bc', '0xe0b7bbe6c72fa40eaec8b9b09ecde6264d6a8e25', 'token_basma'),
 (9, '0xf7dd746a613fb6362d44ecedeb743f62ade6c3aa', '0xf0e2b0bcdc8df1339343575ce89b208988bcb3d0', 'kara_liste,komisyon_ayari'),
 (10, '0x47c7ba1cb159f14ed5140d565f32d6562d8e2dfd', '0x6feae4bc0401e36e4be3f2f794dae6909ec2122c', 'token_basma'),
 (11, '0x22986d2a6dc41713a13449af7252770fd984da6a', '0x62f4fc5e590381d1a3367146498e36f3a3921b47', '-'),
 (12, '0x16f15a3a002f771723c4c4869dcb86c946559ed5', '0xedbdafaa60de547d9e1390609eba4b2ce494315f', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (13, '0x73fa10802a028bb14fb774e76c23f133827d9c8e', '0xa06c50c112bea25a3965653b724edb5d7b85f5b6', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (14, '0x791ee64115f8965aa85c96655eebd02f81fb02ac', '0x93c8fcd19a4177ae8eab99d4c0223bb718a61406', '-'),
 (15, '0x54698263f0dc9fea49fc4b158e5e523cad7e56a5', '0x259026004d2451f3a00c78f0a4395a5e00e1e99b', 'token_basma'),
 (16, '0x00f2ff403057ef138c903989fa9d2c2f34572f8d', '0xdb43c5acf16d6ff09a91c1deb666cd68758be499', 'islem_limiti'),
 (17, '0x3270aefc1ed275faa3295843b2f2618a54447a5b', '0x6a95274c15e1a2df28e68781853e2468eb569003', 'token_basma'),
 (18, '0xbfd575c7b32e452c78cbc4112f6cf9f0bdee5840', '0x0ddcecd7b68a292fc64d9a4ef74d973762f4d565', 'token_basma'),
 (19, '0xc87e2b27f7477668cc7b97e929953802590049f7', '0x5379b9d2b7a873d220ddcacb1930fe2d51c98a94', 'komisyon_ayari'),
 (20, '0xf591e7350438e3841cc9714e4cbfa0956592a8e3', '0xca3d3ced8285460f1d388af73ad032029f1ba231', 'token_basma'),
 (21, '0xfbb7dde8e0791f8b6ace109ad44cd2313f1c7107', '0x764c1d6716b847083a921824d71bea3fc0fac57a', '-'),
 (22, '0x7a2a38179624f9d1d8f2aee990877bdd83dd9ffd', '0x2f2885d6534f68e5bada0e4128602fd20c331973', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (23, '0x89fcf46929b734df1a228bdf2410b7d71c3a21da', '0xe282c3d0c22824483a954131982f820d55223751', '-'),
 (24, '0xbc389a01ccb05ddeca7c731683760cb52931f08b', '0xe66d165fa92caa7bf82cc4d0eff17e6889632565', 'token_basma,komisyon_ayari'),
 (25, '0x936aa31c4d9ad8c4bbc4f73cbfa399d4106639f1', '0x46873f654e0c9fdee4b5db60a2056b8949bc99f5', 'token_basma,komisyon_ayari,islem_limiti'),
 (26, '0x24bdd1c41c68735e3eaaa756f0b3d6bb2db4c5e5', '0xf92d24f4d63d78d69062fed81faebf7887f8666f', 'token_basma'),
 (27, '0xcfb13e770bdae2bc5842561c2aeb38c28bb8bbd6', '0x8a3cbaa2c4e224b00a5e3353b0c60f2188a981b3', 'kara_liste,islem_limiti'),
 (28, '0x0e861edeaf3d954c963152b658bf1cc1c4dd7c80', '0x85ee45046144aae6e99dce697e099b3ed1497221', '-'),
 (29, '0x7188c48c63ca3e6adc4510079b62dae0caeef3e7', '0xe3586483dee45b4fa32ecf679d99675c9884297d', 'token_basma,komisyon_ayari,islem_limiti'),
 (30, '0x86f94568c9d87be640d859f48c080ad2f5e03cef', '0xd3dc9e514e9b32cff995af263658b4967d3b2b82', '-'),
 (31, '0x38973ff6104a64c2d5d66d3f50a5fcd415f7b40d', '0x5f5b3fe267c131f1680f3f64f835484d591a6d55', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (32, '0x6657c90d9bc99f2def423339ed6e7dc142da13ef', '0x2c8944dfd06de99a6d2c42cc7087c6f4cf94841a', 'token_basma,komisyon_ayari,islem_limiti'),
 (33, '0x503ab01a178a839e211264ea55bd58ba24fa0e6b', '0x9bcae9e85da6d14f9fa5257cb3742aefc53eee05', 'token_basma'),
 (34, '0xce841abb70f8385b78aff7ce107e9e740a7454ad', '0x715d58aad4cdbd38d16efda06bf1fb4d1b2c6a64', '-'),
 (35, '0xd5745a490f14cda24bed11156d91eb7a77c8cb1b', '0x37c8e1fdcadd3ecd06e2c785f60abe33aba15cc3', 'token_basma'),
 (36, '0xd806c5d1b820c352196c70cb672cbff8cb3d9778', '0x33fb9b70285a03866af3713353011a862dac2728', 'token_basma'),
 (37, '0x891dd3c05e998b1a01f02fc00f775c80cc04bd8e', '0x007d0c85539d670cd6e88e81d2538af198b3743a', 'token_basma'),
 (38, '0x723b23f44b3e3a0fa029044b6326fba41eddf5e6', '0x21e73c15db8d1e8dd009221442f10a0ca4127b3a', 'islem_limiti'),
 (39, '0x3371de12e8734c76f70479dae3a9f3dc80cdceab', '0xe1d0c66031b529dcd0043438807825eff7aada44', 'token_basma,komisyon_ayari'),
 (40, '0x179a18f9a0be611925cc2937900c09206032f434', '0xfceeb2f5dd30a0521fea04a6b9d6b02279d5bae5', 'komisyon_ayari,islem_ac_kapa,islem_limiti'),
 (41, '0xac0bb5b3dc094963a74ea001f848fece3a8c7ca6', '0x36a5ae6a6d9acae452d328d155b9d9e03cca5600', 'komisyon_ayari,islem_limiti'),
 (42, '0xf1a949cb4b08a96ddbaec9ffa4125b681a51be18', '0x2dbb59cf165d2c268c5d9e15ce5f47cad043e568', '-'),
 (43, '0x5816b0d64c95c679c7e06f5a0264e8cdb03db59b', '0x242226ec1935fcc320e429b2e1bf21bf609da7db', 'token_basma'),
 (44, '0xeb1c1d0c174fd03fc26aca563a26c605dd735709', '0x1b043366b46d252be6c1f2b7922fd78fbaee66df', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (45, '0xd53c2d52e0374f5c83b567751c0a40d7a8f6e495', '0x4a95e13886800645462de7ba528f2d9305a6a377', '-'),
 (46, '0x3d6e8e15be65efa71734cf9d5d83b2da95f1c918', '0xe816391f54cec07075347b07050e98d5db69ce0d', 'token_basma'),
 (47, '0xe9d7d2e930df7a7f02419b01d9355e5e66d6a216', '0x6f956a0554edc07c293bed8979663e2945aea3d2', 'islem_limiti'),
 (48, '0x7e28ad03787189282ad25f19b0d937fd64c27af1', '0x745eb12ad20fcf7a3dc6c0e59709452c90ece96c', 'islem_limiti'),
 (49, '0x602f5f550a5c62603b140565cb63714afcb23182', '0x0d1474853aae16a2225b7eccebb2e57953a7974b', 'islem_limiti'),
 (50, '0x2214dadaa588f4290cf07bc88e56053d0eb58c6e', '0xdb4a6c3b304a8488f04d91e35911e212c738057c', 'islem_ac_kapa,islem_limiti'),
 (51, '0xba9fdcb9a66b1f54e0a7033713232f9b4b858ab5', '0xbc88e491a5b741dd6fd9849ae4c616c55252919e', '-'),
 (52, '0x6142424158097843fed689f451d32e64c62a9234', '0x4de2b07f2beb2917b2a0cac661b4018274ded321', 'komisyon_ayari,islem_ac_kapa,islem_limiti'),
 (53, '0x2bfef5e467511493b7b133f9401b49d31acbf8eb', '0x60cdd16546eb1d633c8ba1c1148eb56aadaca16a', 'token_basma,komisyon_ayari,islem_limiti'),
 (54, '0x89aeca7d3cc04f50e9d2bb635ad84fe8f7e77a9d', '0x307148757db13e68b341b041072a07d93ce831de', 'token_basma'),
 (55, '0x464fdb8affc9bac185a7393fd4298137866dcfb8', '0x0612f7b15779ca6ddbe927f92d6c4144fbae1485', 'token_basma'),
 (56, '0x90e632f4f0e6d0eff8c76f089d7556b8d7b63ee4', '0x44f0805e77ec0cf754f9fb10196c1f894b88db2c', 'komisyon_ayari,islem_limiti'),
 (57, '0xb6a2855f5468dfe2d6299ddffaa6b98e73e67754', '0x3c6f392d70341be404c9b03c698626223104ab5f', 'token_basma'),
 (58, '0x49ab33a9d1f9598aa5c5fb4ba11ad2d2b5fe84e3', '0xd24a7bcc657233495c0d9b0527a23829bd36056f', 'kara_liste,token_basma,komisyon_ayari,islem_ac_kapa,islem_limiti'),
 (59, '0x672c7a1539ba4e631262131009d7405b302414f7', '0x9430d9fcbdf1b51d716afa4dd0ee1e7967857ae3', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (60, '0x6d0081857009cb79014df13e34fc49192f66aee1', '0xcc75cb67a55ec98688490d6e642743f2c42a1873', 'token_basma'),
 (61, '0xb99837a79efdda2e73e8ed000e3f1f33936b8b29', '0x9eff8960090ad5e8a458165ceda0d487b3a0df23', 'islem_limiti'),
 (62, '0x1a609ae019bc528bfbf9bfdb3696dd01ecb0b74c', '0x3b87abf2090398f98b53775997d92c642f4f10fa', 'token_basma'),
 (63, '0x3b12284c0e534e3a246457133d40a7f00b3866da', '0x7ebd24f55770cd304bd381f869b24baf7efc951a', 'kara_liste'),
 (64, '0x33f391f4c4fe802b70b77ae37670037a92114a7c', '0x68a5ff743041e533034071b2a0f34d771b13352a', 'token_basma'),
 (65, '0xbb2b4ee0335936c01d98a3a332f1ab34c1808464', '0xaf5da7f5a26221b94b6b66b6e3e687ccf27bd7bf', '-'),
 (66, '0x0d5c5b9d6339a7483f5f11858f36dfa88286b68e', '0x4fd7f5a12c75f2e4aa5c0b469eaa6b3ff115b3ad', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (67, '0x724a4dbc096e8553120ec99d975ca62c1e4f9f51', '0xaca52998a3cba700cd9d1f344d9fdfba3eb10ac9', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (68, '0xb09834fa4d01c6ec44cdc530b8fa7c3e46384125', '0xb10fa3733869ad1042b5744d5b68b3ef7b2b891b', 'komisyon_ayari,islem_limiti'),
 (69, '0x7973765a7498eef6a205371e185760b2e3e58026', '0x0b885ca62f19e109f8597f968b4dae8a927d558c', '-'),
 (70, '0xef6344de1fcfc5f48c30234c16c1389e8cdc572c', '0xe7ec53f495cc554e636db1bcfbb2d81e808d92c5', '-'),
 (71, '0xa5fcc86ac2840254eb2aec3fda1d6ee6d9247d8a', '0x22254262f7cf5c38814016cf11631ec8d47f4ec1', '-'),
 (72, '0x5a4c29d88788638598b89c797a8ad483ec27fd30', '0x60d3227a8762cfa5a2ca7c2f3dbc138c4f5370d8', 'token_basma,komisyon_ayari'),
 (73, '0x6a42644439a1b0cb3d5620e8c0e7e5701f89b810', '0xfd1f05980d6967f5db2093dfc357ce3bf77ac65e', '-'),
 (74, '0x5bc52b5367b637bec5f818e69208eb9f03c426ee', '0x843d3a40ac3d32b6fd5b434f4524ad224c21a174', '-'),
 (75, '0x10994aa2fb8e6ba5d9fb2bc127ff228c4fe6167f', '0xc2e6e17845844e3673bb248b7fa9e260a67e333f', 'token_basma,komisyon_ayari'),
 (76, '0xbedbc53d33c44f7d6aa3cae071f1477e3e337e51', '0x7415202c76a18c09e8aaa920119c039dd7a2e3e1', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (77, '0x423c53de4a14655283fef788b59d20970c6da912', '0x34bc3061d241acfc7abc06a4f9ed6b5454761643', 'token_basma'),
 (78, '0x5a50b3d55e9a1089029824a26caaa8f2abfc4bb0', '0x0c52de7bb69edd144d58d772fab1cd196919f5ef', '-'),
 (79, '0xca808163a4d0c5d0960d2a604b598db70fd84b80', '0x681ff81fa615274b297b0b6c6136d4c967f16c2e', 'komisyon_ayari'),
 (80, '0xa20fcd8cfa055d65c9565dd1c89c89ddcc2309d3', '0x4c1e80d790bb7edb6c4efee080d9806f453cb5ea', 'token_basma,komisyon_ayari,islem_limiti'),
 (81, '0x0f1487037e6ff29767baac282c0e17dd6b631cbe', '0xcad3993291442b73ac515c81b0dc800a276703fb', '-'),
 (82, '0x8c9d0e9d27fb15a96cd8ad714929502f4f1995bf', '0x4c4f05f0876592829b3caf81d394353183ed2b18', 'komisyon_ayari'),
 (83, '0x26706466dab2198db52082cbc235e2280527aadd', '0x6352cc5c429d8562a577d733f8f0b927b5a8d61f', 'islem_limiti'),
 (84, '0x3f45d142ac87166944702098266a5771ba3d40aa', '0x65ec566ec7c23534e63df792918c3afe72f280ce', '-'),
 (85, '0x696f9f1dad79c8d5776c077a97e2afd382f080eb', '0xd7b6732d3f76d3a57669ee88de30b6042253b4c3', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (86, '0x5709ca4f095d7c5d699e06085b380dd5b4805d92', '0xdec82aa2541aa61ce9a6e634b3b03fedf0e08795', 'token_basma'),
 (87, '0xf14b9adf84812ba463799357f4dc716b4384010b', '0x5e62de3fab648c2b83af866edffb23799bf22cd0', 'komisyon_ayari'),
 (88, '0xfde19f0de7a4e7eca8ab29c9f202a21a3b3503de', '0x8f2b237943359d3e30ca5e0cbefbe78e4710e30b', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (89, '0x18f462815e21b6dacd2803d8d840972a399e7bcc', '0x7638d7167dc92bb486d17a352ab9fcd608228a4f', 'token_basma'),
 (90, '0xf6dbe88ba55f1793ff0773c9b1275300f830914f', '0xf9726998eb707aac679758cc54cf28af85a89fd4', '-'),
 (91, '0x7cec018ceef82339ee583fd95446334f2685d24f', '0xf38424fb7da8603e331aca2acb6cef8aed469fe2', 'komisyon_ayari,islem_limiti'),
 (92, '0x4fab740779c73aa3945a5cf6025bf1b0e7f6349c', '0xcdc477f2ccff2d8883067c9f23cf489f2b994d00', 'komisyon_ayari'),
 (93, '0x13db9034c9ca6cb739887288fce790544a476f8c', '0x78160ba77f39419070ee622262c46ee9ed546c20', 'islem_ac_kapa,islem_limiti'),
 (94, '0xad8614802a66a3ac1f6ce273af1775228c686f5d', '0xfce0067c03a89064fa09202c89632c8d4331a9a4', '-'),
 (95, '0xb43b289f36aee954e0fd3bf81b439a271623fe30', '0xae898ceb3d7a84ec2a7816d35b9db586cae548f5', 'token_basma'),
 (96, '0xc3a9b0ad0338b698f1fdc6d98934b3e401aeb258', '0x8070dc01ec7f8ba01623f09711d6e341bb884bc7', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (97, '0x103d7469a78e20f062459b71a9142574dc30efdb', '0xd7f8c5ed369f1433c604cc8ed27d25dfc12f88f8', '-'),
 (98, '0x61ab5c7e3c467216caa3a1d93a573605c692469c', '0xb93609253f0761a3f46c9bb42d52d7e179e587ac', '-'),
 (99, '0x81f8992a1fb3ba2088fad50b6717250b8634e82b', '0x59c2b01ca525d23630d59bab4928c92abd11b01a', '-'),
 (100, '0xe0a2106853265a55ce8ea9b88702a7e907543faa', '0x10821919cc67d2e2ca037039ff04aa0a8272bc58', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (101, '0xfd63e521c7cd1a1c7bc8da731c2b957738e49540', '0xff8adbcf49264adca2ad6bdd323eae1f7b040089', 'token_basma,komisyon_ayari,islem_limiti'),
 (102, '0x3636369771653b0741962d4d4806495b068bd14a', '0x3e49ff025d9b1304c4b041bc6ce6f781ab39c580', 'token_basma,komisyon_ayari'),
 (103, '0x99ee2e4c0441edd908ff59b0468644d3b754a97d', '0x98ef18b69d7af26f9f63ff13be5615443bb766d9', '-'),
 (104, '0x0c186bf281e7756a53c1dfe369b2e05dd1f6cb33', '0xefeb12801b4acae38db6b4c7412f58cc319ac330', 'token_basma'),
 (105, '0xddaddd4f73abc3a6552de43aba325f506232fa8a', '0x0ed2b16d5ac4a997f896562f7e8a8a357c1f8222', '-'),
 (106, '0x6460b9954a05714a1a8d36bac6d8bc9b657352d7', '0xa06ea8dcbef3fee861cdbf9d9772bc04e454d3d4', 'kara_liste,token_basma'),
 (107, '0x3a42f897011572c2d6c069273f74314171d7ab76', '0xb94404dcd6b95a69a92e05b3edda3366d2e8443f', '-'),
 (108, '0x893f6346676c20c5fbc773bb4ab824f4e8e6d0e9', '0x5db15d6817de8df033e6b48538ca5a46bfc9992a', '-'),
 (109, '0x37c967fb285d1a766f5dd2224add8d8875045b1f', '0x985fd1afb3b6a8287dc308cdcc467ac7244adba4', 'kara_liste,komisyon_ayari,islem_limiti'),
 (110, '0xe9fba30ff18d305fea49836939eaca55f26c019c', '0x758ddf37606fe2e0771918ec340e11aa9960370f', 'komisyon_ayari,islem_limiti'),
 (111, '0x7260f95243668176d51d05a517be4a624154a39c', '0x73a625dae492f530624cdb05897d38d39cdd1823', 'komisyon_ayari,islem_ac_kapa,islem_limiti'),
 (112, '0x9190bd950d1ce48840bed3c8de7ed650a8a37fa9', '0xe30b2b1961a9333083b9f947ee39696904511438', 'kara_liste,komisyon_ayari,islem_ac_kapa,islem_limiti'),
 (113, '0x6fa04bdd3daf9979a2afc7036ac473528bdefa6a', '0xb7aeeddaffef037dc95aee8f9e3658fe7c38eaa6', 'islem_limiti'),
 (114, '0xa023440fc124c42b0cddbc77dd235323ff0e2270', '0xcd1008a73a1ca48e37e7da0120d7f361f88b9c42', 'islem_limiti'),
 (115, '0xd4001fe746e108daad04b767cbc4481a0be59b00', '0x3d86badd0b64af78c050bf255b501d4d67358bbe', 'token_basma'),
 (116, '0x5091aed52ad421969254e48d29aa1d1807e1870b', '0x05f61bd9292ff93c24a47b731db11bf1143977a3', 'token_basma'),
 (117, '0xbc4f10c010bdc0966707e9267b4f6dc597faf374', '0x96b5ae8ce47554dd2604618d358a408c129272c0', 'token_basma'),
 (118, '0x3f4e02741b155f5ce8d6190d294d4f916125b896', '0xb9cb192b42fe777bad5eb8e183daf93591da3c19', 'token_basma'),
 (119, '0x9040e237c3bf18347bb00957dc22167d0f2b999d', '0xe94272661fd46362e5dd247221e0fc018a298d09', 'token_basma'),
 (120, '0x53dd62b6132d08774a04a1225d322b25f10ef5ae', '0xe17200bbe0dd43291ba07af3e2a56f971024e892', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (121, '0x6bf14f332ccf8d2c3be05cefbd878e197bd01006', '0xe11848b13738d62e0868d71cc9b780f9d03dec5d', 'token_basma'),
 (122, '0x491c9a23db85623eed455a8efdd6aba9b911c5df', '0xa2ef67fa7d9d7782c86ffa59a8776f8856e9cc7c', '-'),
 (123, '0xcbe40c0efe2c40fab7018e6d901ad1b97712426f', '0x4329da08c4f7621cde8fccbb57aaa2acc2fe7cbc', 'token_basma'),
 (124, '0x1fa99e01a0d4c00360cde4e017c1c1e3c0c51c92', '0x83284a504a9a81e7d6a4a1447ea39436497acf62', 'token_basma'),
 (125, '0x24f4fe50f396ce359c493b4a80735622cedcccdc', '0x304872a6d0faf474a7d8e43d874880a5199a4e34', '-'),
 (126, '0x1199997a33fac8a64d19ff9e11a890bce7b52b7e', '0x1f9f62f08170e2478d872b20144e3207085d3a0a', 'token_basma'),
 (127, '0xc78f17651155fd6f6c1a2569b5341eb7f6f52426', '0x4bdec632797d8c8c339ef73b24d0fd5b576c8ee6', 'islem_ac_kapa'),
 (128, '0x6c7b97c7e09e790d161769a52f155125fac6d5a1', '0xedbbd8b0b5013135ac5c3b0a866f974a2e4d62b4', 'token_basma'),
 (129, '0x3f18f5d87826b249d022e0215fb500f8992e72a6', '0x6b06a5f7153c5f33ee7a5941a57efb7998208e14', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (130, '0x3877de5f6f091c3500553b9b61d654ec4190fba9', '0xacd9d6a5c42f528ceaa6984498b282971fedb8b9', 'komisyon_ayari,islem_limiti'),
 (131, '0xcd184c85e9db387fd982af5e519d7746b921b97a', '0x11a08d6014cf8bfd785a3b425213feb5169196d2', '-'),
 (132, '0x3fa745f8c9706feeeb17e910f92a6f1c93b8a745', '0x3b3361975c18999501d14732c480808590145d17', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (133, '0x95a8a98727272ed6ee7b7834c081e55801dcd9e5', '0xd707feeeceb16b33a80c20f399a1dcd2b0ef2bd8', 'token_basma'),
 (134, '0x5b834c820c3925feefdf80b2d56459f553e5c6da', '0x362e36b48d2bb759db9a02cce6579ec46f21e4be', 'token_basma,islem_limiti'),
 (135, '0x6b8c87add93a7e872cf2e08685643c94929467cc', '0xb3188bf0af1868d444b5d13d894218f069ec31d0', 'komisyon_ayari,islem_ac_kapa,islem_limiti'),
 (136, '0x566b8733f4348691635d83c73cc54c77e9f58da8', '0x5a39b48091339772b71d8f0de895e86178e45828', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (137, '0xc6c2d96ee4c55bab51fe6b0b9aa40032abe65180', '0x7788570f6e6ef748540f751809c02b3ef718e420', 'token_basma,komisyon_ayari'),
 (138, '0x76852855f4545aeaa297485b2c76bacbe9d9fdd0', '0x54d838175a4cabf16c9246d1bc854e2fc2e26620', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (139, '0xf55a654f9eed704729b0875aff729e26a2ea5268', '0x39e67d5ad0cba708d30fa28e2090ae8aaed35789', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (140, '0x1b8f98191294238f0a158c781e819147e7d8c8cb', '0xd04c1ec6da12d14d0b67ce9cd5997635fa7fb3ac', 'token_basma'),
 (141, '0x073adb81dc123fc6c38d96897aa445e125620d52', '0x2f8e09fe5896a55352a31b16c917efa26d3e66e9', 'token_basma,komisyon_ayari'),
 (142, '0x4ebc2f71dbdec00763c4ccb78555198a6ff3e7b2', '0xf30d58373504bb8927e6b4bb539cf7d37cbe80bb', '-'),
 (143, '0x293a191197a766f588d21b8f29fc059984246c64', '0x06eb2c0d7283afaa2d5d6511ff12d0ab219604e8', 'token_basma'),
 (144, '0x739763a258640919981f9ba610ae65492455be53', '0x65d0a154d2425ce2fd5fed3bdae94d9a9afe55ce', '-'),
 (145, '0xd7e1ebd7f8687dea5de7d94d93fd2b65ef3fc52a', '0xa2dae37802b9057593c1165aa3f5257cd0fb8f6c', 'token_basma'),
 (146, '0xcd438934ccaf12858e9284471e272b3b14e15dfc', '0xbe2cb300719a444db4f3cd2bd1c4284c63fe40ba', '-'),
 (147, '0x695c0e6eb0c4e8612387d33613bcc106ffaec80b', '0x148c6661cb13789fda84988d8af469518b7848bd', 'kara_liste,komisyon_ayari,islem_ac_kapa'),
 (148, '0xa0c1dbfc154df81ec0309b52a9eca5426bd3b2a6', '0xefbc46b29b9be290c8b6ccd96c6c8f236a996394', 'komisyon_ayari'),
 (149, '0xd54835ab54d4e658f8155e423c11c0fad4d43ce8', '0x59545fea0b1d32e098ef7055b754f05658e344e0', 'token_basma'),
 (150, '0xdb54e9735367300a358563ac3182cc28bdb565cc', '0x1a87c7aef99dd41462ebbc0ad364506dcf38efc4', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (151, '0xed363bafb0f50d99c6599427741d0380628b27f2', '0xbf8e5b541f785e1edce8ba8e918a70c54b8b0a12', '-'),
 (152, '0x677f9463321b9eafd6ef6c89dd81c31769d68ce4', '0xe5f98c6d601691c74977537dfe155e6e2d0e3085', 'token_basma'),
 (153, '0xc3eed3171c570aa088af01f801da015cea9f3b0b', '0x4da16b64e31321e553d249b5775a4b182cd322c5', 'token_basma,komisyon_ayari,islem_limiti'),
 (154, '0x5cb3ce6d081fb00d5f6677d196f2d70010ea3f4a', '0x2b4909ac8aed7a7b582591a01ac067939cd96908', 'token_basma'),
 (155, '0x15a4328bdda20e28e6a864ba17ba18327ba5cbf7', '0x0165b0fc62cf1a0fdf50ced97321430fd1693ddb', 'komisyon_ayari,islem_ac_kapa,islem_limiti'),
 (156, '0x207ec9f55226b87cae76c095a6a3bd53d33781b9', '0x6f2f05ebe7ccae91070d6eb1db6ac0fec94810fc', 'kara_liste,token_basma,komisyon_ayari'),
 (157, '0x060a890048dcb6d39f3f30066fab3d874d24ca48', '0x5810b168e4b5aa66d91762d99be2e9e1370e4fdf', 'kara_liste,islem_limiti'),
 (158, '0x773258b03c730f84af10dfcb1bfaa7487558b8ac', '0xc3638b905e0b153cf24c3a99835e6a0ec0d3493f', 'token_basma'),
 (159, '0x10dde579934cf5ad4cfa5d8c2c8a1af3bd663529', '0xaf98857dc320c37d741bda0db0d414494077e3ba', '-'),
 (160, '0xea6695bf4fdff7ae4d888464624ee5a6c19f85a2', '0x1e1f39e2ef2a9a8a0a88483c4d2074758ba9a295', 'token_basma,komisyon_ayari,islem_limiti'),
 (161, '0x4a7a520e27a43fbae65495e1009a2ae3a7d6c46c', '0x5d2dc91a54f2657865712c2f57acb26f9b2b95c8', 'token_basma'),
 (162, '0xb66e83e9d34e836ef234b72af218eb8196e83c92', '0xe14c6119fb2ef92e2a879c0b810ffafb338e8288', 'token_basma,komisyon_ayari,islem_limiti'),
 (163, '0x76634b77fa4da63aece17d93a34043b6b1e0a159', '0x60b5aa0a8a484e260abe83ea4c710d09b9feec79', 'token_basma,komisyon_ayari,islem_limiti'),
 (164, '0x6e2896de90f026c03245b8e37f34b63c5d87c522', '0x8b8d82553f28ca2b74342a1bc6484310feece49e', 'kara_liste,komisyon_ayari,islem_limiti'),
 (165, '0x3da849bfa3c2dd6f599a4ec59f1331216a43618a', '0xb3d4f2668135865ef2c09392897dd855538210f9', 'kara_liste,token_basma,komisyon_ayari,islem_limiti'),
 (166, '0xa7120e0cfbf988cc0de1f6d56c9fd79481721a3c', '0xe569446eb5bc0c90054ce7460db18df4a671a304', 'token_basma'),
 (167, '0x53c70d8e7fa313d97789cb73691571e2f1efd145', '0xae843de84bf5d96a475a119540bb82cfba936d20', '-'),
 (168, '0xccbd5dd16c82bf9c31eb24496d59ad4040e747b6', '0x213f99de84ad957837fd2845282d0a299d0e88df', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (169, '0xe6925060bcb3d89b5a331fb2bbc0142278e2af5c', '0x3abde8ef619cd7b5bc75e54a032906fd2c89b61d', 'komisyon_ayari,islem_ac_kapa'),
 (170, '0x3e6eed7c0269cfa369eae58e8d0e5a379fbe344b', '0x1233854da99907c8e2944627f5e23f7204dfadd0', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (171, '0x90ca6f352255568f747907fc5b10a64091e6c6d2', '0x240bd83acea85301a973c764a73034fff66e88c5', '-'),
 (172, '0xe24002e8c3b05ff393aea7967d422a687d3eba4f', '0xb0ac0431f796f9f91af45732af6f476e61a3e6e3', '-'),
 (173, '0xa5d7fdd37600b009746be994005e3f38e3b66740', '0x3194c08ec6492f89c45b0510e57d69f59bc35c89', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (174, '0x9ab8432a7794566c27f051c087adedbf64337eea', '0xf0a3c6787ff0c6d912060fa156e2fd925974f93f', 'token_basma'),
 (175, '0x84810bcf08744d5862b8181f12d17bfd57d3b078', '0x3d07f6e1627da96b8836190de64c1aed70e3fc55', '-'),
 (176, '0x97ad070879be5c31a03a1fe7e35dfb7d51d0eef1', '0x2dee8349aed97b83ec551bd308b9b04c3fe605b2', '-'),
 (177, '0xd6df88e56d4e326864af3a792ca299f09fd2b176', '0x06671c11ebb25ea8415d725de55dacc21c69037f', '-'),
 (178, '0xa2eecb40b232fb5968b70df5a2fb89541e31374a', '0xa8400cdef7ba43ebeb4fb4496169f5a63c20cfe1', 'islem_ac_kapa,islem_limiti'),
 (179, '0xcbfb937a75f8baf9d94e064cc90b1c045f7c25fa', '0xd64473ea6b7ffcbd2987f1d398e9decc8bc83d66', 'komisyon_ayari,islem_ac_kapa,islem_limiti'),
 (180, '0x6e850b1590197c3ff88fee3328e8eec2e5ca17c2', '0x8951e6f87a53b90cd273939ef90122618d910be6', '-'),
 (181, '0xb8a15b4ed89943d0381a71eac50715c4faa0609b', '0xcf10b39bcef4170407331911e69e5e6eabc6baac', 'islem_ac_kapa,islem_limiti'),
 (182, '0xbf6ff49ffd3d104302ef0ab0f10f5a84324c091c', '0x2729dbde598d54ce4fa5cee1098306438bd4ed90', 'token_basma'),
 (183, '0x6e4bc8e95aad8929bcebb5156e7b0f19d3a99148', '0x71174ef24a4a288a3c3c1b9a39603f43e045050a', 'token_basma'),
 (184, '0x6b24cf724078e55cda7e15c8bf5c7fced9932ea9', '0x66177d4efa9d99accefa85c2daee51b2d329fb7c', 'token_basma'),
 (185, '0x0305416d494995b81de13556a6977bb96d1b7abf', '0xae39e956381eb04ecbbe5e8419f117bf45345412', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (186, '0xf1838fea06122e9c91ed7083d500ccc478e7584a', '0x570957b4aa7c97371e52cfa02613c22f283818b8', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (187, '0xd0535d7bf438a231a4cc49db62b93dfa4b675df4', '0x463a60b07ce8667ef443a50280d166bc03364e64', '-'),
 (188, '0x87add554a22f39d083922701fc2dbf23ce005558', '0x9b02b6b38b5730b4b93a05bfd05cfbcb4028c882', '-'),
 (189, '0x9f58636eb2fca756eb402b126c3e00c9cc7b17f4', '0x8515f4d643629f39e1640fa6e7de4b199d536c36', 'token_basma'),
 (190, '0xc65f85fd35eb0d5ffff2545ea9c571eab87bd396', '0xaa676a52d6ff1bc93019fd6583018adfcf9e6e0d', '-'),
 (191, '0xba749c748078a7a58a402d2f012b534de3bfb9b8', '0xb2ab0b74802b637b89479cf3069e87ab7caff3cb', 'kara_liste,token_basma'),
 (192, '0x856710ea0007af7bdc387fe54f64db51dddaf0a2', '0x4cb57a0b9298cb43b21cea7eed1cdb8f05e60131', 'islem_limiti'),
 (193, '0x5f65805294092c222e6262b46d156a23285fa9b2', '0xd3f16ef2848f48cfe8abb9a86f2611651deec5d9', 'komisyon_ayari,islem_ac_kapa'),
 (194, '0xc691b37ce3ee0a593dfdaf0e56e3fdd4d61aefcc', '0x4bd64ab64da8c0403a4d364daccdb384cebe8e3c', '-'),
 (195, '0xacbd826394189cf2623c6df98a18b41fc8ffc16d', '0x797ccc4f0d1403d21c7d151d2b55661c53130608', 'token_basma'),
 (196, '0x80f4f8390a1f390c3fdc6d42f5d2c132e06e0e1c', '0x82065e3002b5bfa1620845ab60480f6682761af7', 'kara_liste,islem_ac_kapa,islem_limiti'),
 (197, '0xaed6dcac4d6630393c5a85f3fe180dc5743d79d1', '0x93e86f3fbc653cfbb7537a626bceaec5280e6f5f', 'token_basma'),
 (198, '0x2456ace5d3979b28558635a3ee8fee228d06ae96', '0xb376e0f490fb98d6c8d9db40d8b6e0238e1c52d0', '-'),
 (199, '0x75e89fd4a397453d241417e431d9e1aa68380325', '0xd14a44ff7399f96ade3f12aa2217cabcdbdd28a3', 'token_basma,komisyon_ayari,islem_limiti'),
 (200, '0x560dfad1e30042c833a2922f0b729138d703784b', '0x678b2fa6af093e62f521cc0980572d1e6fc97a7e', 'token_basma'),
]

   
        main()
    finally:
        input("Kapatmak icin Enter'a basin.")if __name__ == "__main__":
    try:
        main()
    except Exception as hata:
        print("PROGRAM HATASI:", hata)
    finally:
        input("\nKapatmak icin Enter'a basin...")