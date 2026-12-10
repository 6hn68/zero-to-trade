# zero-to-trade

[English](README.md) | [简体中文](README_zh.md) | [Español](README_es.md) | [Português](README_pt.md) | [Français](README_fr.md) | [العربية](README_ar.md) | [Русский](README_ru.md) | [Deutsch](README_de.md) | [日本語](README_ja.md) | [한국어](README_ko.md) | [Türkçe](README_tr.md) | [Bahasa Indonesia](README_id.md)

트럭 타이어 수출에서 귀찮은 부분을 처리하는 작은 커맨드라인 도구 모음입니다. 누구에게 연락할지, 바이어가 실제로 무엇을 물었는지, 얼마에 견적을 낼지, 컨테이너에 몇 개가 들어가는지, 마지막 견적송장(프로포마 인보이스) 작성까지 다룹니다.

Python 3.10 이상, 표준 라이브러리만 사용, 네트워크 연결 없음. 클론해서 바로 실행하면 됩니다.

    git clone https://github.com/Lukus6/zero-to-trade
    cd zero-to-trade
    python -m tradekit --help

`data/`의 샘플 데이터는 모두 지어낸 것입니다. 회사명은 가상이고 모든 주소는 `.example`로 끝납니다.

## match: 우리 회사에 맞는 바이어 순위 매기기

회사 정보를 JSON 파일에 적고(품목, 규격, 보유 인증, 목표 시장, MOQ, 월 생산능력, 가격대) 바이어 목록을 넘겨 주세요.

    $ python -m tradekit match data/profile.example.json data/buyers.example.json --top 2
     1. 1.000  Kilima Truck Parts (Kenya)
          target market (Kenya); sizes 2/2 match; orders 4 ctr, meets MOQ; budget price band; importer
          email: sales@kilimatruckparts.example  [company website contact page]
          phone: +000 0000 0000  [trade fair exhibitor list]
     2. 1.000  Djibouti Transit Supply (Djibouti)
          ...
    11 filtered out: Lakeside Motors (category mismatch), Al Noor Tyres Trading (needs SASO), ...

인증은 필수 조건입니다. 바이어가 SONCAP이나 INMETRO를 요구하는데 우리에게 없으면 그 바이어는 제외되고 이유가 출력됩니다. 가격으로는 해결할 수 없는 문제이기 때문입니다.

연락처는 출처(회사 웹사이트, 참가업체 목록)가 있을 때만 보여 줍니다. 개인정보로 표시된 것, 출처가 없는 것, GitHub에서 가져온 것은 모두 버립니다. 도구는 크롤링을 하지 않으니 바이어 목록은 직접 준비하세요.

`--mode rules`(기본값)는 구조화된 필드를, `--mode bm25`는 바이어의 자유 텍스트 설명만, `--mode hybrid`는 둘을 섞어서 씁니다. 바꾸기 전에 아래 수치를 먼저 보세요.

## inquiry: 무엇을 물었고 무엇이 빠졌나

    $ echo "hi, price for 12R22.5 one container to Lagos" | python -m tradekit inquiry
    score 70/100
      sizes      12R22.5
      quantity   1x container
      port       Lagos
    missing: incoterm, payment, lead_time

    Hi there,

    Thanks for the inquiry. To get you an exact price I need a few details:
    1. Do you want the price FOB China or CIF/CFR to your port?
    2. What payment terms do you normally use (for example 30% T/T deposit, balance against B/L copy)?
    3. When do you need the goods shipped?

바이어가 실제로 쓰는 표기를 알아듣습니다: `3 x 40 HC`, `CNF`, `LC at sight`, `TT 30/70`, `315/80 r22.5`. "22.5 tires"는 수량으로 읽지 않습니다.

## quote: EXW에서 CIF까지, 그리고 역제안을 받았을 때 남는 이익

    $ python -m tradekit quote --exw 118 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
      EXW      118.00
      FOB      121.21
      CFR      138.71
      CIF      139.17
      (insurance 0.46/pc)

운송 비용은 수량으로 나눠 배분합니다. CIF는 금액의 110%로 보험을 듭니다: `CIF = CFR / (1 - 1.1 * rate)`.

바이어가 CIF 135로 역제안했습니다. 단위 원가가 104라면 그래도 할 만한가요?

    $ python -m tradekit quote --offer 135 --term CIF --cost 104 --qty 240 --inland 350 --port-fees 420 --freight 4200 --insurance 0.003
    offer 135.0 CIF: logistics 21.15/pc, profit 9.85/pc = 2363.08 total (7.3%)

## load: 컨테이너당 타이어 개수

    $ python -m tradekit load 315/80R22.5 40HQ --kg 68 --history data/load_history.example.json
    315/80R22.5 in 40HQ: 239 pcs (geometry 176 x 1.358 from 2 past loads, same size)
      weight 16,252 kg of 26,500 kg payload, limited by volume

여기서는 두 가지를 합니다. 먼저 타이어 폭과 외경으로 단순한 기하 계산을 합니다. 눕혀서 쌓는 방식과 세워서 줄 세우는 방식 중 더 많이 들어가는 쪽을 씁니다. 실제 적재할 때는 타이어를 서로 끼워 넣기 때문에 이 숫자보다 훨씬 많이 들어갑니다. 그래서 과거 적재 기록 파일을 주면 실제/기하 비율의 중앙값(같은 규격 우선, 없으면 같은 컨테이너)을 구해 곱합니다. 기록이 없으면 그렇다고 알려 줍니다. 그다음 컨테이너 최대 적재중량과 무게를 비교합니다.

미터법 규격은 규격 문자열에서 계산합니다. `12R22.5`, `12.00R20` 같은 인치 규격은 `tradekit/sizes.py`의 작은 표에서 가져옵니다. 필요한 규격은 직접 추가하세요.

## pi: 견적송장

    $ python -m tradekit pi data/order.example.json -o pi.html
    wrote pi.html

독립적으로 동작하는 HTML 파일 하나를 만듭니다. 어느 브라우저에서나 열리고 PDF로도 깔끔하게 인쇄됩니다. 행별 금액과 선수금은 수량과 단가로 계산하며 입력값을 그대로 복사하지 않습니다.

## 얼마나 잘 동작하나

`python eval/run_eval.py`를 실행하면 아래 결과를 1초 안에 모두 다시 계산합니다.

바이어 매칭: 가상 바이어 30곳, 판매자 프로필 2개, 관련도는 수작업 채점(2 = 먼저 연락, 1 = 시도해 볼 만함, 0 = 맞지 않음):

| mode   | P@5  | nDCG@10 |
|--------|------|---------|
| bm25   | 0.70 | 0.708   |
| rules  | 1.00 | 0.964   |
| hybrid | 1.00 | 0.964   |

주의: 규칙과 라벨을 같은 사람이 썼기 때문에 규칙이 유리할 수밖에 없습니다. 텍스트 검색만 쓰면 확실히 더 나쁘고, 10% 섞어도 동점일 때 순서를 가르는 정도로만 도움이 됩니다.

문의 정보 추출: 바이어 말투로 쓴 문의 20건, 라벨 붙은 값 75개에서 precision 1.00, recall 0.99. 이 20건은 패턴을 작성할 때도 썼으므로 홀드아웃이 아니라 학습 데이터 점수로 봐야 합니다. 남은 오류는 수량 없이 쓴 "40 feet container"입니다.

`eval/llm_extract.py`에 선택적인 LLM 단계가 있습니다. 모델이 필드를 채우고, 돌려준 값은 모두 원문에서 찾을 수 있어야 하며 없으면 버립니다. 같은 20건에서 정규식보다 낫지 않았기 때문에(자세한 내용은 [eval/RESULTS.md](eval/RESULTS.md)) 꺼 두었습니다.

## 테스트

    python -m unittest discover -s tests -t .

## 라이선스

MIT
