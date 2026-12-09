"""알트고르 스캐너: Bitget USDT 선물 공개 시세로 알트코인의 롱·숏 점수를 계산해 data.json 으로 저장.
실행: pip install requests && python altgor_scan.py   (API 키 불필요)
5분마다 cron 등으로 돌리고, data.json 을 앱이 읽도록 호스팅하세요."""
import json, math, sys, time, requests

BASE = "https://api.bitget.com/api/v2/mix/market"
TOP_N = 150          # 거래대금 상위 몇 개만 분석할지
MIN_VOL = 2_000_000  # 24시간 거래대금(USDT) 하한
SKIP_BASE = {"BTC","ETH","USDC","PAXG","XAUT"}  # 메이저·스테이블·금 토큰 제외
# 주식·ETF·지수·환율·원자재 (알트코인이 아닌 것). 완벽하지 않으니 결과를 직접 확인하세요.
NON_CRYPTO = set("""AAL AAOI AAPL AAPU ABBV ABNB ACHR ADBE ADI ADVANTEST AEHR AKAM AMAT AMC AMDL AMD AMGN AMKR AMZN AMZU ANDD ANET ANTD ANTO ANUU APLD APP ARM ARQQ ASML ASTS ASX AVAV AVGO AVUV AXON AXTI BA BABA BAC BB BE BHARTIARTL BHP BIDU BILL BITO BKNG BLSH BMNR BOTZ BP BRKB BR BX BYD BZ CAT CBRS CCJ CCL CEG CFG CGNX CIEN CL CLSK CLS CMCSA COIN CONL COP COPPER CORZ COST CP CRCL CRDO CRML CRM CRWD CRWV CSCO CSX CVNA CVX CXMT DAMD DDOG DELL DE DFEN DHR DIA DIS DJT DKNG DOOD DOOSBOT DOOSENER DRAM DXY DXYZ EBAY EIDO ETN EURUSD EWH EWJ EWT EWY EWZS EWZ F FASTRETAILING FCX FISV FLEX FLNC FOXA FRHC FTNT FUTU FWDI FXI GBPUSD GDX GE GEV GFS GGLL GIGADEVICE GILD GLW GME GNRC GOOGL GPRO GPS GS GTLB HANMI HDFCBANK HD HINDUNILVR HIVE HLT HONHAI HOOD HPE HPQ HSI HUT HYUNDAI IBB IBIT IBKR IBM ICICIBANK IGV INDA INFY INTC INTW IONQ IREN ISRG ITC ITUB IWM JD JEPQ JIO JMKE JNJ JOBY JP225 JPMUFG JPM JPSONY KAKAO KBFG KIA KIOXIA KLAC KMB KOPN KORU KO KR200 KTOS KUAISHOU KWEB LASERTEC LEN LGELECTRONICS LGENERGY LIN LITE LLY LMT LNG LRCX LWLG MAR MARA MA MCD MDB MDT MEDIATEK MEITUAN MELI META MET METU MINIMAX MO MP MRK MRNA MRVL MSCI MSFT MSFU MSTR MSTU MS MUFG MURATA MU MUU MVLL NANYA NATGAS NAVER NBIS NDX100 NEM NET NFLX NIO NKE NOC NOW NTAP NU NVDA NVDL NVD NVO NVS OKLO OKTA ONDS OPENAI ORCL OUST OXY PANW PBR PCVX PDD PEP PFE PG PLTR POLYMARKET POPMART PYPL QBTS QCOM QLD QQQ QUBT RDDT RDW RELIANCE RGTI RIO RIVN RKLB ROK SAMSUNGEM SAMSUNG SBIN SBUX SDGR SGOV SHEIN SHELL SHOP SITM SKHYNIX SKHY SMCI SMH SMIC SMR SNDK SNOW SNPS SOFI SOFTBANK SONY SOXL SOXS SOXX SP500 SPCX SPMO SPOT SPX SPY SPYM SQQQ SSBIOLOGICS TAIYOYUDEN TBT TCS TEAM TEM TENCENT TER TLT TMF TM TOKYOEL TOYOTA TQQQ TSEM TSLA TSLL TSM TTWO TWASX TWDELTA TWLO TWTSM TWUMC TXN TZA UBER UNH URNM USAR USDBRL USDJPY UVXY V VALE VEEV VKTX VLO VOO VRT VST VXUS WALSIN WDC WEN WINBOND WMT XAG XAU XBI XIAOMI XLE XLF XLK XLU XLV XNDU XOM XPD XPT YAGEO YINN ZHIPU ZS""".split())

def is_alt(base):
    return not (base in SKIP_BASE or base in NON_CRYPTO or base.endswith("HKD") or base.endswith("STOCK"))

def get(path, **params):
    for _ in range(4):
        r = requests.get(f"{BASE}/{path}", params={"productType": "USDT-FUTURES", **params}, timeout=15)
        if r.status_code == 429:           # 한도 초과: 잠깐 쉬고 재시도
            time.sleep(1.5); continue
        r.raise_for_status()
        j = r.json()
        if j.get("code") != "00000": raise RuntimeError(j)
        return j["data"]
    raise RuntimeError("rate limited")

def ma(a, n, e): return sum(a[e-n+1:e+1]) / n
def cl(x): return max(0.0, min(1.0, x))

def backtest(P):
    """5일선이 20일선을 위로 넘으면 롱, 아래로 내려가면 숏으로 전환 (1배, 수수료·펀딩비 제외)."""
    eq, pos, t = 1.0, 0, 0
    for i in range(21, len(P)):
        eq *= 1 + pos * (P[i]/P[i-1]-1)
        a, b, a0, b0 = ma(P,5,i), ma(P,20,i), ma(P,5,i-1), ma(P,20,i-1)
        if a0 <= b0 and a > b: pos, t = 1, t+1
        elif a0 >= b0 and a < b: pos, t = -1, t+1
    return dict(ret=eq-1, hold=P[-1]/P[21]-1, trades=t)

def analyze(P, V):
    """P: 종가, V: 거래대금 (오래된 것 -> 최신). 롱 점수와 숏 점수를 각각 100점 만점으로 계산."""
    e = len(P) - 1
    p, m5, m20, m60 = P[e], ma(P,5,e), ma(P,20,e), ma(P,60,e)
    ret1, ret7 = p/P[e-1]-1, p/P[e-7]-1
    vs = V[e] / (sum(V[e-20:e]) / 20)
    rs = [P[i]/P[i-1]-1 for i in range(e-19, e+1)]
    mu = sum(rs)/20; sd = math.sqrt(sum((x-mu)**2 for x in rs)/20)
    sV = 20*cl((vs-.8)/1.7); sS = 20*(1-cl((sd-.02)/.06))
    lp = [30*cl((ret7+.1)/.3), sV, 10*(p>m20)+10*(m5>m20)+10*(m20>m60), sS]
    sp = [30*cl((-ret7+.1)/.3), sV, 10*(p<m20)+10*(m5<m20)+10*(m20<m60), sS]
    L, Sh = round(sum(lp)), round(sum(sp))
    q5, q20 = ma(P,5,e-3), ma(P,20,e-3)
    cross = "golden" if q5<=q20 and m5>m20 else "dead" if q5>=q20 and m5<m20 else None
    return dict(price=p, ret1=ret1, ret7=ret7, vs=vs, m5=m5, m20=m20, m60=m60,
                long=L, short=Sh, side="long" if L>=Sh else "short", score=max(L,Sh), edge=abs(L-Sh),
                lp=lp, sp=sp, cross=cross, align=p>m5>m20>m60, bear=p<m5<m20<m60,
                spike=ret1>=.05 and vs>=1.8, dump=ret1<=-.05 and vs>=1.8, hot=ret7>=.25,
                bt=backtest(P),
                series=dict(c=P[-40:], m5=[ma(P,5,i) for i in range(e-39,e+1)],
                            m20=[ma(P,20,i) for i in range(e-39,e+1)],
                            m60=[ma(P,60,i) for i in range(e-39,e+1)]))

def main():
    tick = get("tickers")
    cand = []
    for t in tick:
        base = t["symbol"].replace("USDT", "")
        vol = float(t.get("usdtVolume") or 0)
        if is_alt(base) and vol >= MIN_VOL:
            fr = t.get("fundingRate")
            cand.append((vol, t["symbol"], base, float(fr) if fr not in (None, "") else None))
    cand.sort(reverse=True); cand = cand[:TOP_N]
    out = []
    for vol, sym, base, fr in cand:
        try:
            c = get("candles", symbol=sym, granularity="1D", limit="100")
            c.sort(key=lambda r: int(r[0]))
            if len(c) < 62: continue          # 상장 직후 코인은 이평선 계산 불가
            P = [float(r[4]) for r in c]; V = [float(r[6]) for r in c]
            out.append(dict(symbol=base, vol24h=vol, funding=fr, **analyze(P, V)))
        except Exception as ex:
            print("skip", sym, ex, file=sys.stderr)
        time.sleep(0.1)                        # 초당 10회 정도로 여유 있게
    out.sort(key=lambda x: -x["score"])
    json.dump(dict(updated=int(time.time()), coins=out), open("data.json","w"), ensure_ascii=False)
    print(f"완료: {len(out)}개 코인 → data.json")

if __name__ == "__main__":
    main()
