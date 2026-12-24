"""수원국 리스크 (초안) · 매일 아침 한 번, 문서 1개(meta/geo)에 저장

1) 외교부 여행경보: 공공데이터포털 '외교부_국가·지역별 여행경보'(+ 특별여행주의보)
   - 키: MOFA_TRAVEL_KEY, 없으면 DATA_GO_KR_KEY(조달청과 같은 공공데이터포털 키, 해당 API 활용신청 필요)
2) 지진: USGS 규모 4.5 이상 최근 7일 (키 없음) — 사업지·수원국에서 600km 안
2-1) GDACS(UN·EU) 태풍·홍수·화산·산불 주황·빨강 경보 (키 없음) — 600km 안
2-2) WHO 감염병 발생 소식(Disease Outbreak News, 키 없음) — 나라 단위
3) 뉴스 이벤트: Google 뉴스·네이버 뉴스에서 '나라 이름 + 사건 단어' 제목만 (분쟁·테러·홍수·태풍 등)

대시보드(assets/geo.js)가 이 문서를 읽어 지도·여행경보·이벤트 목록을 그린다.
국가·도시 좌표와 이벤트 분류 단어는 assets/geo.js 와 같게 유지.
공개 로그에는 건수만 남긴다.
"""
import hashlib
import html
import logging
import math
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import httpx

from . import config, store
from .sources import news

log = logging.getLogger(__name__)

# 국가: (이름, 영문명, 위도, 경도) — assets/geo.js GEO_COUNTRY 와 같게
COUNTRY = {
    "HN": ("온두라스", "Honduras", 15.2, -86.2), "NI": ("니카라과", "Nicaragua", 12.9, -85.2), "SV": ("엘살바도르", "El Salvador", 13.8, -88.9), "CR": ("코스타리카", "Costa Rica", 9.7, -83.8), "PA": ("파나마", "Panama", 8.5, -80.8), "DO": ("도미니카공화국", "Dominican Republic", 18.7, -70.2), "BR": ("브라질", "Brazil", -14.2, -51.9),
    "TZ": ("탄자니아", "Tanzania", -6.4, 34.9), "PK": ("파키스탄", "Pakistan", 30.4, 69.3), "KE": ("케냐", "Kenya", 0.2, 37.9),
    "MN": ("몽골", "Mongolia", 46.9, 103.8), "LA": ("라오스", "Laos", 19.9, 102.5), "ID": ("인도네시아", "Indonesia", -2.5, 118.0),
    "KR": ("한국", "South Korea", 36.5, 127.9), "VN": ("베트남", "Vietnam", 14.1, 108.3), "KH": ("캄보디아", "Cambodia", 12.6, 104.9),
    "BD": ("방글라데시", "Bangladesh", 23.7, 90.4), "PH": ("필리핀", "Philippines", 12.9, 121.8), "UZ": ("우즈베키스탄", "Uzbekistan", 41.4, 64.6),
    "ET": ("에티오피아", "Ethiopia", 9.1, 40.5), "GH": ("가나", "Ghana", 7.9, -1.0), "MM": ("미얀마", "Myanmar", 21.9, 95.9),
    "LK": ("스리랑카", "Sri Lanka", 7.9, 80.8), "NP": ("네팔", "Nepal", 28.4, 84.1), "RW": ("르완다", "Rwanda", -1.9, 29.9),
    "UG": ("우간다", "Uganda", 1.4, 32.3), "TN": ("튀니지", "Tunisia", 33.9, 9.5), "EG": ("이집트", "Egypt", 26.8, 30.8),
    "BO": ("볼리비아", "Bolivia", -16.3, -63.6), "PY": ("파라과이", "Paraguay", -23.4, -58.4), "CO": ("콜롬비아", "Colombia", 4.6, -74.3),
    "PE": ("페루", "Peru", -9.2, -75.0), "EC": ("에콰도르", "Ecuador", -1.8, -78.2), "GT": ("과테말라", "Guatemala", 15.8, -90.2),
    "SN": ("세네갈", "Senegal", 14.5, -14.5), "MZ": ("모잠비크", "Mozambique", -18.7, 35.5), "CM": ("카메룬", "Cameroon", 7.4, 12.4),
    "NG": ("나이지리아", "Nigeria", 9.1, 8.7), "TR": ("튀르키예", "Turkey", 39.0, 35.2), "UA": ("우크라이나", "Ukraine", 48.4, 31.2),
    "GE": ("조지아", "Georgia", 42.3, 43.4), "AZ": ("아제르바이잔", "Azerbaijan", 40.1, 47.6), "KZ": ("카자흐스탄", "Kazakhstan", 48.0, 66.9),
    "KG": ("키르기스스탄", "Kyrgyzstan", 41.2, 74.8), "TJ": ("타지키스탄", "Tajikistan", 38.9, 71.3), "TL": ("동티모르", "Timor-Leste", -8.9, 125.7),
    "JO": ("요르단", "Jordan", 31.2, 36.5), "ML": ("말리", "Mali", 17.6, -4.0), "MG": ("마다가스카르", "Madagascar", -19.4, 46.7), "AO": ("앙골라", "Angola", -12.3, 17.5), "CI": ("코트디부아르", "Ivory Coast", 7.6, -5.5), "IN": ("인도", "India", 22.0, 79.0), "MA": ("모로코", "Morocco", 31.8, -7.1), "ZM": ("잠비아", "Zambia", -13.5, 27.8), "ZW": ("짐바브웨", "Zimbabwe", -19.0, 29.9), "MW": ("말라위", "Malawi", -13.2, 34.3), "BF": ("부르키나파소", "Burkina Faso", 12.3, -1.6), "BJ": ("베냉", "Benin", 9.6, 2.3), "TG": ("토고", "Togo", 8.6, 1.0), "CD": ("콩고민주공화국", "DR Congo", -2.9, 23.7), "CG": ("콩고", "Congo", -0.8, 15.2), "SD": ("수단", "Sudan", 15.6, 30.0), "SS": ("남수단", "South Sudan", 7.3, 30.3), "NE": ("니제르", "Niger", 17.4, 9.4), "TD": ("차드", "Chad", 15.3, 18.7), "GN": ("기니", "Guinea", 10.4, -10.9), "SL": ("시에라리온", "Sierra Leone", 8.5, -11.8), "LR": ("라이베리아", "Liberia", 6.4, -9.4), "MR": ("모리타니", "Mauritania", 20.3, -10.3), "GM": ("감비아", "Gambia", 13.45, -15.4), "BI": ("부룬디", "Burundi", -3.4, 29.9), "GA": ("가봉", "Gabon", -0.6, 11.8), "GQ": ("적도기니", "Equatorial Guinea", 1.6, 10.5), "ZA": ("남아프리카공화국", "South Africa", -29.0, 25.1), "BW": ("보츠와나", "Botswana", -22.2, 23.8), "NA": ("나미비아", "Namibia", -22.1, 17.2), "DJ": ("지부티", "Djibouti", 11.7, 42.6), "SO": ("소말리아", "Somalia", 6.0, 46.2), "DZ": ("알제리", "Algeria", 28.2, 2.6), "IQ": ("이라크", "Iraq", 33.0, 43.7), "YE": ("예멘", "Yemen", 15.9, 47.6), "LB": ("레바논", "Lebanon", 33.9, 35.9), "PS": ("팔레스타인", "Palestine", 31.9, 35.2), "AF": ("아프가니스탄", "Afghanistan", 33.8, 66.0), "BT": ("부탄", "Bhutan", 27.4, 90.4), "MV": ("몰디브", "Maldives", 3.2, 73.2), "TH": ("태국", "Thailand", 15.1, 101.0), "PG": ("파푸아뉴기니", "Papua New Guinea", -6.5, 145.0), "FJ": ("피지", "Fiji", -17.8, 178.0), "SB": ("솔로몬제도", "Solomon Islands", -9.6, 160.2), "AM": ("아르메니아", "Armenia", 40.3, 44.9), "TM": ("투르크메니스탄", "Turkmenistan", 39.1, 59.4), "MD": ("몰도바", "Moldova", 47.2, 28.5), "RS": ("세르비아", "Serbia", 44.0, 20.8), "BA": ("보스니아헤르체고비나", "Bosnia and Herzegovina", 44.2, 17.8), "AL": ("알바니아", "Albania", 41.1, 20.1), "HT": ("아이티", "Haiti", 19.0, -72.7), "JM": ("자메이카", "Jamaica", 18.1, -77.3), "CU": ("쿠바", "Cuba", 21.6, -79.0), "GY": ("가이아나", "Guyana", 4.8, -58.9), "AR": ("아르헨티나", "Argentina", -35.4, -65.2), "MX": ("멕시코", "Mexico", 23.9, -102.5),
    # 수원국이 아닌 나라
    "CN": ("중국", "China", 32.6, 110.6), "US": ("미국", "United States", 39.8, -98.6), "RU": ("러시아", "Russia", 61.5, 90.0), "JP": ("일본", "Japan", 35.5, 136.8), "DE": ("독일", "Germany", 51.0, 9.6), "IR": ("이란", "Iran", 33.7, 51.6), "FR": ("프랑스", "France", 47.4, 2.8), "GB": ("영국", "United Kingdom", 52.6, -1.6), "IT": ("이탈리아", "Italy", 42.6, 12.2), "ES": ("스페인", "Spain", 39.5, -3.0), "PL": ("폴란드", "Poland", 51.8, 19.1), "CA": ("캐나다", "Canada", 46.6, -89.6), "SA": ("사우디아라비아", "Saudi Arabia", 24.3, 43.7), "MY": ("말레이시아", "Malaysia", 3.6, 103.6), "VE": ("베네수엘라", "Venezuela", 9.6, -68.2), "KP": ("북한", "North Korea", 39.9, 127.0), "AU": ("호주", "Australia", -34.0, 145.2), "TW": ("대만", "Taiwan", 24.1, 120.7), "RO": ("루마니아", "Romania", 45.7, 25.1), "CL": ("칠레", "Chile", -35.4, -71.8), "NL": ("네덜란드", "Netherlands", 52.1, 5.3), "SY": ("시리아", "Syria", 34.9, 37.1), "BE": ("벨기에", "Belgium", 50.9, 4.4), "GR": ("그리스", "Greece", 38.8, 23.4), "CZ": ("체코", "Czechia", 49.9, 15.5), "PT": ("포르투갈", "Portugal", 39.5, -9.1), "SE": ("스웨덴", "Sweden", 59.0, 15.8), "HU": ("헝가리", "Hungary", 47.3, 19.3), "AE": ("아랍에미리트", "United Arab Emirates", 25.1, 55.3), "BY": ("벨라루스", "Belarus", 53.5, 27.6), "IL": ("이스라엘", "Israel", 32.2, 35.0), "AT": ("오스트리아", "Austria", 47.7, 14.8), "CH": ("스위스", "Switzerland", 47.1, 8.0), "HK": ("홍콩", "Hong Kong", 22.3, 114.2), "BG": ("불가리아", "Bulgaria", 42.7, 25.1), "LY": ("리비아", "Libya", 31.3, 15.3), "ER": ("에리트레아", "Eritrea", 14.9, 38.9), "DK": ("덴마크", "Denmark", 55.8, 11.2), "SG": ("싱가포르", "Singapore", 1.4, 103.8), "FI": ("핀란드", "Finland", 61.4, 24.9), "SK": ("슬로바키아", "Slovakia", 48.6, 18.8), "NO": ("노르웨이", "Norway", 61.4, 10.2), "NZ": ("뉴질랜드", "New Zealand", -41.3, 174.0), "IE": ("아일랜드", "Ireland", 53.1, -7.1), "OM": ("오만", "Oman", 23.3, 57.4), "CF": ("중앙아프리카공화국", "Central African Republic", 5.6, 18.4), "KW": ("쿠웨이트", "Kuwait", 29.2, 48.0), "HR": ("크로아티아", "Croatia", 45.2, 16.7), "UY": ("우루과이", "Uruguay", -33.7, -56.4), "LT": ("리투아니아", "Lithuania", 55.2, 24.0), "QA": ("카타르", "Qatar", 25.3, 51.5), "LS": ("레소토", "Lesotho", -29.5, 27.9), "MK": ("북마케도니아", "North Macedonia", 41.8, 21.5), "SI": ("슬로베니아", "Slovenia", 46.2, 15.0), "LV": ("라트비아", "Latvia", 56.8, 24.3), "GW": ("기니비사우", "Guinea-Bissau", 11.9, -15.4), "XK": ("코소보", "Kosovo", 42.6, 20.9), "BH": ("바레인", "Bahrain", 26.2, 50.6), "TT": ("트리니다드토바고", "Trinidad and Tobago", 10.5, -61.4), "EE": ("에스토니아", "Estonia", 59.2, 25.3), "MU": ("모리셔스", "Mauritius", -20.2, 57.6), "CY": ("키프로스", "Cyprus", 35.0, 33.4), "SZ": ("에스와티니", "Eswatini", -26.4, 31.2), "KM": ("코모로", "Comoros", -12.1, 43.8), "ME": ("몬테네그로", "Montenegro", 42.6, 19.1), "LU": ("룩셈부르크", "Luxembourg", 49.5, 6.1), "SR": ("수리남", "Suriname", 5.8, -55.2), "CV": ("카보베르데", "Cabo Verde", 15.9, -23.8), "MT": ("몰타", "Malta", 35.9, 14.5), "BN": ("브루나이", "Brunei", 4.8, 114.7), "BS": ("바하마", "Bahamas", 25.8, -78.0), "BZ": ("벨리즈", "Belize", 17.6, -88.5), "IS": ("아이슬란드", "Iceland", 64.3, -21.5), "VU": ("바누아투", "Vanuatu", -17.7, 168.3), "BB": ("바베이도스", "Barbados", 13.1, -59.6), "ST": ("상투메프린시페", "Sao Tome and Principe", 0.3, 6.7), "WS": ("사모아", "Samoa", -13.8, -171.8), "LC": ("세인트루시아", "Saint Lucia", 14.0, -61.0), "KI": ("키리바시", "Kiribati", 1.4, 173.0), "FM": ("미크로네시아", "Micronesia", 6.9, 158.2), "GD": ("그레나다", "Grenada", 12.1, -61.8), "VC": ("세인트빈센트그레나딘", "Saint Vincent and the Grenadines", 13.1, -61.2), "TO": ("통가", "Tonga", -21.1, -175.2), "SC": ("세이셸", "Seychelles", -4.6, 55.5), "AG": ("앤티가바부다", "Antigua and Barbuda", 17.1, -61.8), "DM": ("도미니카연방", "Dominica", 15.3, -61.4), "MH": ("마셜제도", "Marshall Islands", 7.1, 171.4), "KN": ("세인트키츠네비스", "Saint Kitts and Nevis", 17.3, -62.7), "PW": ("팔라우", "Palau", 7.5, 134.6), "NR": ("나우루", "Nauru", -0.6, 166.9), "TV": ("투발루", "Tuvalu", -8.5, 179.2),
}
# 사업명·기사 제목에 있으면 그 도시 좌표 — assets/geo.js GEO_CITY 와 같게
CITY = {
    "다카르": (14.72, -17.47), "티에스": (14.79, -16.93), "생루이": (16.03, -16.5), "아루샤": (-3.37, 36.68), "므완자": (-2.52, 32.9),
    "음베야": (-8.9, 33.46), "탕가": (-5.07, 39.1), "페샤와르": (34.01, 71.58), "퀘타": (30.18, 66.99), "파이살라바드": (31.42, 73.08),
    "물탄": (30.2, 71.47), "라왈핀디": (33.6, 73.05), "키수무": (-0.09, 34.77), "나쿠루": (-0.3, 36.07), "엘도레트": (0.51, 35.27),
    "다르항": (49.49, 105.92), "에르데네트": (49.03, 104.08), "팍세": (15.12, 105.8), "사반나켓": (16.57, 104.75), "수라바야": (-7.25, 112.75),
    "반둥": (-6.91, 107.61), "메단": (3.6, 98.67), "마카사르": (-5.15, 119.43), "덴파사르": (-8.65, 115.22), "누산타라": (0.97, 116.7),
    "하이퐁": (20.86, 106.68), "껀터": (10.03, 105.79), "후에": (16.46, 107.59), "냐짱": (12.24, 109.19), "시엠레아프": (13.36, 103.86),
    "시아누크빌": (10.63, 103.52), "바탐방": (13.1, 103.2), "쿨나": (22.85, 89.54), "실렛": (24.89, 91.87), "라지샤히": (24.37, 88.6),
    "일로일로": (10.72, 122.56), "클라크": (15.19, 120.55), "바기오": (16.4, 120.6), "부하라": (39.77, 64.42), "나망간": (41.0, 71.67),
    "페르가나": (40.38, 71.79), "누쿠스": (42.46, 59.6), "디레다와": (9.6, 41.85), "메켈레": (13.5, 39.47), "바하르다르": (11.59, 37.39),
    "하와사": (7.06, 38.48), "쿠마시": (6.69, -1.62), "타말레": (9.4, -0.85), "테마": (5.67, 0.0), "네피도": (19.76, 96.08),
    "만달레이": (21.96, 96.09), "캔디": (7.29, 80.63), "함반토타": (6.12, 81.12), "자프나": (9.66, 80.02), "포카라": (28.21, 83.99),
    "비라트나가르": (26.45, 87.28), "후예": (-2.6, 29.74), "루바부": (-1.68, 29.26), "엔테베": (0.05, 32.46), "굴루": (2.77, 32.3),
    "진자": (0.42, 33.2), "튀니스": (36.81, 10.18), "스팍스": (34.74, 10.76), "알렉산드리아": (31.2, 29.92), "수에즈": (29.97, 32.55),
    "아스완": (24.09, 32.9), "신행정수도": (30.02, 31.7), "수크레": (-19.05, -65.26), "코차밤바": (-17.39, -66.16), "엘알토": (-16.5, -68.19),
    "오루로": (-17.97, -67.11), "타리하": (-21.53, -64.73), "포토시": (-19.58, -65.75), "시우다드델에스테": (-25.51, -54.61), "엔카르나시온": (-27.33, -55.87),
    "메데진": (6.24, -75.58), "바랑키야": (10.96, -74.8), "카르타헤나": (10.39, -75.48), "아레키파": (-16.41, -71.54), "쿠스코": (-13.53, -71.97),
    "트루히요": (-8.11, -79.03), "피우라": (-5.19, -80.63), "이키토스": (-3.75, -73.25), "쿠엥카": (-2.9, -79.0), "만타": (-0.95, -80.73),
    "케찰테낭고": (14.83, -91.52), "산페드로술라": (15.5, -88.03), "레온": (12.44, -86.88), "산타아나": (13.99, -89.56), "리몬": (9.99, -83.03),
    "콜론": (9.36, -79.9), "산티아고데로스카바예로스": (19.45, -70.7), "리우데자네이루": (-22.91, -43.17), "마나우스": (-3.12, -60.02), "마푸토": (-25.97, 32.57),
    "베이라": (-19.84, 34.84), "나칼라": (-14.56, 40.69), "남풀라": (-15.12, 39.27), "야운데": (3.85, 11.5), "두알라": (4.05, 9.7),
    "아부자": (9.08, 7.4), "라고스": (6.52, 3.38), "카노": (12.0, 8.52), "포트하커트": (4.82, 7.03), "앙카라": (39.93, 32.86),
    "이스탄불": (41.01, 28.98), "이즈미르": (38.42, 27.14), "키이우": (50.45, 30.52), "리비우": (49.84, 24.03), "오데사": (46.48, 30.73),
    "하르키우": (49.99, 36.23), "트빌리시": (41.72, 44.79), "바투미": (41.64, 41.64), "쿠타이시": (42.27, 42.7), "바쿠": (40.41, 49.87),
    "아스타나": (51.17, 71.45), "알마티": (43.24, 76.89), "쉼켄트": (42.32, 69.6), "비슈케크": (42.87, 74.59), "두샨베": (38.56, 68.79),
    "후잔트": (40.28, 69.62), "딜리": (-8.56, 125.58), "바우카우": (-8.47, 126.45),
    "리마": (-12.05, -77.04), "라파스": (-16.5, -68.15), "산타크루스": (-17.78, -63.18), "아순시온": (-25.26, -57.58), "보고타": (4.71, -74.07), "키토": (-0.18, -78.47), "과야킬": (-2.17, -79.92), "과테말라시티": (14.63, -90.51), "테구시갈파": (14.07, -87.19), "마나과": (12.11, -86.24), "산살바도르": (13.69, -89.22), "산호세": (9.93, -84.08), "파나마시티": (8.98, -79.52), "산토도밍고": (18.49, -69.93), "브라질리아": (-15.79, -47.88), "상파울루": (-23.55, -46.63),
    "나이로비": (-1.29, 36.82), "몸바사": (-4.04, 39.67), "다르에스살람": (-6.79, 39.21), "도도마": (-6.16, 35.75), "잔지바르": (-6.17, 39.2),
    "울란바토르": (47.89, 106.91), "비엔티안": (17.97, 102.63), "루앙프라방": (19.89, 102.13), "다카": (23.81, 90.41), "치타공": (22.36, 91.78),
    "하노이": (21.03, 105.85), "호치민": (10.82, 106.63), "다낭": (16.05, 108.2), "메콩델타": (10.03, 105.78), "프놈펜": (11.56, 104.93),
    "타슈켄트": (41.3, 69.24), "사마르칸트": (39.65, 66.96), "민다나오": (7.6, 125.0), "다바오": (7.07, 125.61), "마닐라": (14.6, 120.98), "세부": (10.32, 123.89),
    "카라치": (24.86, 67.01), "이슬라마바드": (33.68, 73.05), "라호르": (31.55, 74.34), "자카르타": (-6.21, 106.85), "아디스아바바": (9.03, 38.74),
    "아크라": (5.6, -0.19), "콜롬보": (6.93, 79.86), "카트만두": (27.72, 85.32), "키갈리": (-1.95, 30.06), "캄팔라": (0.35, 32.58), "카이로": (30.04, 31.24), "양곤": (16.84, 96.17),
    "암만": (31.95, 35.93), "바마코": (12.64, -8.0), "안타나나리보": (-18.88, 47.51), "루안다": (-8.84, 13.23), "아비장": (5.36, -4.01), "뉴델리": (28.61, 77.21), "라바트": (34.02, -6.83), "루사카": (-15.39, 28.32), "하라레": (-17.83, 31.05), "릴롱궤": (-13.96, 33.77), "와가두구": (12.37, -1.52), "코토누": (6.37, 2.39), "킨샤사": (-4.32, 15.31), "브라자빌": (-4.27, 15.28), "하르툼": (15.5, 32.56), "니아메": (13.51, 2.11), "은자메나": (12.13, 15.06), "코나크리": (9.64, -13.58), "프리타운": (8.48, -13.23), "몬로비아": (6.3, -10.8), "누악쇼트": (18.08, -15.98), "반줄": (13.45, -16.58), "기테가": (-3.43, 29.93), "리브르빌": (0.39, 9.45), "말라보": (3.75, 8.78), "프리토리아": (-25.75, 28.19), "가보로네": (-24.65, 25.91), "빈트후크": (-22.56, 17.08), "모가디슈": (2.05, 45.32), "바그다드": (33.31, 44.36), "베이루트": (33.89, 35.5), "라말라": (31.9, 35.2), "카불": (34.53, 69.17), "팀푸": (27.47, 89.64), "방콕": (13.75, 100.5), "포트모르즈비": (-9.44, 147.18), "호니아라": (-9.43, 159.95), "예레반": (40.18, 44.51), "아시가바트": (37.95, 58.38), "키시너우": (47.01, 28.86), "베오그라드": (44.79, 20.45), "사라예보": (43.86, 18.41), "티라나": (41.33, 19.82), "포르토프랭스": (18.54, -72.34), "킹스턴": (17.97, -76.79), "아바나": (23.11, -82.37), "조지타운": (6.8, -58.16), "부에노스아이레스": (-34.6, -58.38), "멕시코시티": (19.43, -99.13),
}
# 이벤트 종류 → 제목에서 찾을 단어 (위에서부터 먼저 맞는 것). 지진은 USGS 로 따로 받지만 뉴스에서도 잡음
EVENT_WORDS = [
    ("crime", ("갱단", "카르텔", "마약 조직", "마약조직", "마약왕", "cartel")),  # 치안(2026-12-09): 무장 조직의 총격·습격. 테러·분쟁과 따로 봄
    ("terror", ("테러", "폭탄", "자폭", "폭발 사건", "총격", "납치", "terror", "bomb", "suicide attack", "gunmen", "kidnap")),
    ("war", ("내전", "전쟁", "교전", "무력 충돌", "무력충돌", "쿠데타", "공습", "반군", "civil war", "clashes", "coup", "airstrike", "rebels")),
    ("quake", ("지진", "earthquake")),
    ("volcano", ("화산", "volcano", "eruption")),
    ("storm", ("태풍", "사이클론", "허리케인", "typhoon", "cyclone", "hurricane")),
    ("flood", ("홍수", "침수", "폭우", "산사태", "flood", "landslide")),
    ("fire", ("산불", "wildfire")),
    ("unrest", ("시위", "폭동", "소요", "계엄", "protest", "riot", "martial law")),
    ("crime", ("무장 괴한", "무장괴한", "무장 강도", "무장강도", "급습", "습격", "피습", "armed robbery")),  # 위의 종류에 안 맞는 무장 습격 (단속·비유는 AI 가 거름)
    ("politics", ("선거", "대선", "총선", "정권 교체", "정권교체", "탄핵", "대통령 사임", "총리 사임", "내각 총사퇴", "의회 해산", "정부 해산",
                  "election", "impeach", "resigns", "dissolve parliament")),  # 참고용 (등급에는 안 넣음)
    ("disease", ("콜레라", "에볼라", "엠폭스", "전염병", "감염병", "cholera", "ebola", "mpox", "outbreak")),
]
NEWS_QUERY_WORDS = ["지진", "홍수", "태풍", "테러", "내전", "쿠데타", "폭동", "산불", "콜레라", "선거", "정권"]
CRIME_QUERY_WORDS = ["총격", "갱단", "무장", "납치", "습격"]  # 치안 사건은 위 단어가 기사에 없어 따로 찾음 (예: '마약왕 구하려 병원 급습')
KEEP_DAYS = 365  # 과거 이력(30일 이상)도 볼 수 있게 1년 보관
NEW_DAYS = 14  # 뉴스 이벤트로 새로 넣는 기사의 기간 (오래된 기사가 다시 색인돼 최근 날짜로 들어오는 것을 줄임)
DESC_LEN = 220  # AI 에 같이 주는 검색 결과 요약문 길이 (판정 뒤에는 지움)
QUAKE_KM = 600
KST = timezone(timedelta(hours=9))


def _km(a, b) -> float:
    r = math.pi / 180
    dla, dlo = (b[0] - a[0]) * r, (b[1] - a[1]) * r
    x = math.sin(dla / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin(dlo / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(x))


def project_point(p: dict, i: int = 0):
    if isinstance(p.get("lat"), (int, float)) and isinstance(p.get("lng"), (int, float)):
        return (p["lat"], p["lng"])
    for name, ll in CITY.items():
        if name in (p.get("name") or ""):
            return ll
    c = COUNTRY.get(p.get("country") or "")
    if not c:
        return None
    a = i * 2.4
    return (c[2] + (math.sin(a) * 0.9 if i else 0), c[3] + (math.cos(a) * 0.9 if i else 0))


def targets(projects: list[dict]) -> list[tuple[tuple[float, float], str]]:
    out, seen, idx = [], set(), {}
    for p in projects:
        code = p.get("country") or ""
        idx[code] = idx.get(code, -1) + 1
        pt = project_point(p, idx[code])
        if pt:
            out.append((pt, code))
        if code in COUNTRY and code not in seen:
            seen.add(code)
            out.append(((COUNTRY[code][2], COUNTRY[code][3]), code))
    return out


def classify(text: str) -> str | None:
    t = (text or "").lower()
    for kind, words in EVENT_WORDS:
        if any(w.lower() in t for w in words):
            return kind
    return None


_CITIES: dict | None = None


def _cities(code: str) -> list:
    """그 나라의 도시 목록 [[영문, 위도, 경도, 한글], ...] (assets/cities.json · GeoNames, 화면의 도시 찾기와 같은 파일)"""
    global _CITIES
    if _CITIES is None:
        try:
            from pathlib import Path
            _CITIES = json.loads((Path(__file__).resolve().parent.parent / "assets" / "cities.json").read_text(encoding="utf-8"))
        except Exception:
            _CITIES = {}
    return _CITIES.get(code) or []


def _norm_place(s: str) -> str:
    return re.sub(r"[^a-z0-9가-힣]", "", str(s or "").lower())


def locate(code: str, title: str = "", place: str = "") -> tuple[float, float, str] | None:
    """사건이 일어난 곳 찾기. 제목 속 도시 이름(한글) → AI 가 적어 준 지명(영어) 순. 못 찾으면 None (나라 한가운데에 임의로 찍지 않음)"""
    city = next((c for c in CITY if c in title), None)
    if city:
        return (CITY[city][0], CITY[city][1], city)
    rows = _cities(code)
    # 제목 속 한글 도시 이름 (세 글자 이상만: 짧은 이름은 다른 낱말과 겹침)
    ko = sorted(((r[3], r) for r in rows if len(r) > 3 and len(str(r[3])) >= 3 and str(r[3]) in title), key=lambda x: -len(x[0]))
    if ko:
        r = ko[0][1]
        return (r[1], r[2], r[3])
    if place:
        by = {_norm_place(r[0]): r for r in reversed(rows)}  # 같은 이름이면 앞쪽(큰 도시)
        for part in [place] + [p for p in re.split(r"[,/·]| and ", place) if p.strip()]:
            bare = _norm_place(re.sub(r"\b(city|province|regency|district|state|region|prefecture|county|island)\b", "", part, flags=re.I))
            for key in (_norm_place(part), bare, bare + "city"):  # 'Cebu City' ↔ 'Cebu' 어느 쪽으로 적혀도
                if key and key in by:
                    r = by[key]
                    return (r[1], r[2], r[0])
        # 줄여 적은 이름: 'Santa Cruz' ↔ 'Santa Cruz de la Sierra' (그 이름으로 시작하는 가장 큰 도시, 다섯 글자 이상만)
        key = _norm_place(place)
        if len(key) >= 5:
            r = next((r for r in rows if _norm_place(r[0]).startswith(key)), None)
            if r:
                return (r[1], r[2], r[0])
    return None


def _place_event(e: dict, place: str = "") -> None:
    """뉴스 사건의 자리: 찾으면 그 도시, 못 찾으면 '나라 단위'(noloc · country_level = 거리 규칙에서 빠지고 지도에 찍지 않음)"""
    code = e.get("country")
    hit = locate(code, e.get("title") or "", place or e.get("place_ai") or "") if code in COUNTRY else None
    if place:
        e["place_ai"] = place
    if hit:
        e.update(lat=hit[0], lng=hit[1], place=hit[2], loc="city")
        e.pop("noloc", None)
        e.pop("country_level", None)
    elif code in COUNTRY:
        e.update(lat=COUNTRY[code][2], lng=COUNTRY[code][3], loc="none", noloc=True, country_level=True)
        e.pop("place", None)


# ---------- 1) 외교부 여행경보 ----------
ALERT_URL = "https://apis.data.go.kr/1262000/TravelAlarmService2/getTravelAlarmList2"
SPECIAL_URL = "https://apis.data.go.kr/1262000/SptravelWarningServiceV2/getSptravelWarningListV2"


def _rows(j) -> list[dict]:
    """응답 모양이 조금 달라도 '나라 코드가 있는 줄' 목록을 꺼냄"""
    if isinstance(j, list):
        if j and all(isinstance(x, dict) for x in j) and any("country_iso_alp2" in x for x in j):
            return j
        return [r for x in j for r in _rows(x)]
    if isinstance(j, dict):
        if "country_iso_alp2" in j:
            return [j]
        return [r for v in j.values() for r in _rows(v)]
    return []


def _is_rest(text: str) -> bool:
    """'4단계 지정 지역을 제외한 지역', '2·3 단계 발령 지역 외 전 지역', '전 지역' 처럼 '나머지 지역' 줄인지"""
    t = re.sub(r"\s+", " ", text or "")
    return bool(re.search(r"(제외한|발령 지역 외|지정 지역 외)\s*(전\s*)?지역|^전\s*지역$|나머지\s*지역", t))


def _finish_alert(a: dict) -> None:
    """base = 사업지가 특정 지역에 들지 않을 때의 단계(나머지 지역 단계), partial = 나라 안에서 단계가 다름
    regions = 예전 화면용 요약"""
    zones = a["zones"]
    rest = [z["lv"] for z in zones if z["rest"]]
    a["base"] = min(rest) if rest else min(z["lv"] for z in zones)
    a["partial"] = len({z["lv"] for z in zones}) > 1 or not rest
    a["regions"] = " / ".join(f"{z['lv']}단계 {z['text']}" for z in sorted(zones, key=lambda z: -z["lv"]) if z["text"])[:300]


_YES = ("Y", "YES", "TRUE", "1", "발령", "O")
_NO = ("", "N", "NO", "FALSE", "0", "-", "해당없음", "없음", "NONE", "NULL")


def _special_row(row: dict) -> tuple[str, str, bool]:
    """특별여행주의보 한 줄 → (나라 코드, 발령 내용, 일부 지역 여부). 발령 중이 아니면 코드가 빈 값.
    칸 이름이 문서와 다를 수 있어 넓게 읽음: 내용 칸(…note · remark · txt…)에 글이 있거나, 발령 여부 칸(splimit · splban …)이 Y 일 때만 발령으로 봄"""
    code = (row.get("country_iso_alp2") or "").upper()
    if not code:
        return "", "", False
    val = lambda k: str(row.get(k) or "").strip()
    text = next((val(k) for k in ("splimit_note", "splban_note", "remark", "txt_origin_cn", "evacuate_rcmnd_remark") if val(k).upper() not in _NO), "")
    flags = {k: val(k).upper() for k in row if re.search(r"splimit|splban|sp_?alarm", k) and not k.endswith("note")}
    whole = any(v in _YES for k, v in flags.items() if "partial" not in k)
    part = any(v in _YES for k, v in flags.items() if "partial" in k)
    if flags and not (whole or part) and all(v in _NO or v in ("N",) for v in flags.values()):
        return "", "", False  # 발령 여부 칸이 있는데 모두 아니오
    if not (text or whole or part):
        return "", "", False
    region = val("region_ty")
    partial = (part and not whole) or region == "일부" or (bool(text) and not re.search(r"전\s*지역|전역|전체", text) and region != "전체" and not whole)
    return code, text, partial


def fetch_alerts(get=httpx.get) -> dict:
    key = config.MOFA_TRAVEL_KEY
    if not key:
        return {}
    r = get(ALERT_URL, params={"serviceKey": key, "returnType": "JSON", "numOfRows": 1000, "pageNo": 1}, timeout=30)
    r.raise_for_status()
    out: dict[str, dict] = {}
    for row in _rows(r.json()):
        code = (row.get("country_iso_alp2") or "").upper()
        try:
            lvl = int(str(row.get("alarm_lvl") or "0").strip() or 0)
        except ValueError:
            lvl = 0
        if not code or not lvl:
            continue
        a = out.setdefault(code, {"level": 0, "zones": []})
        a["level"] = max(a["level"], lvl)
        text = str(row.get("remark") or "").strip()
        whole = str(row.get("region_ty") or "").strip() == "전체"
        a["zones"].append({"lv": lvl, "text": text[:200], "rest": whole or _is_rest(text)})
        a["written"] = max(a.get("written", ""), str(row.get("written_dt") or ""))
    for a in out.values():
        _finish_alert(a)
    try:  # 특별여행주의보 (같은 키, 별도 활용신청). 실패해도 여행경보는 저장
        r2 = get(SPECIAL_URL, params={"serviceKey": key, "returnType": "JSON", "numOfRows": 300, "pageNo": 1}, timeout=30)
        r2.raise_for_status()
        rows2 = _rows(r2.json())
        on = [(code, text, part) for code, text, part in (_special_row(row) for row in rows2) if code]
        # 응답 모양을 건수로 남김 (나라 이름·내용 없이 칸 이름과 개수만): 판단이 맞는지 실행 기록으로 확인
        keys: dict[str, int] = {}
        for row in rows2:
            for k, v in row.items():
                if str(v or "").strip():
                    keys[k] = keys.get(k, 0) + 1
        log.info("특별여행주의보 응답: %d줄 · 발령으로 본 줄 %d · 칸별 값 있는 줄 수 %s", len(rows2), len(on), json.dumps(keys, ensure_ascii=False))
        # 응답에 든 나라를 모두 '발령 중'으로 보면 안 됨 (2026-11-24: 전 사업이 경고로 바뀐 원인). 발령 내용이 적힌 줄만 인정하고,
        # 절반 가까운 나라가 발령으로 나오면 읽는 방식이 틀린 것으로 보고 하나도 표시하지 않음
        if rows2 and len(on) > max(40, len(rows2) * 0.4):
            log.warning("특별여행주의보: 발령으로 본 줄이 너무 많아 반영하지 않음 (%d/%d)", len(on), len(rows2))
            on = []
        for code, text, part in on:
            a = out.setdefault(code, {"level": 0, "base": 0, "partial": False, "regions": "", "zones": []})
            a["special"], a["special_text"], a["special_partial"] = True, text[:200], part
    except Exception as e:
        log.warning("특별여행주의보 실패: %s", type(e).__name__)
    return out


HISTORY_URL = "https://apis.data.go.kr/1262000/CountryHistoryService2/getCountryHistoryList2"
HISTORY_PAGE = "https://www.0404.go.kr/bbs/travelAlertAjmt/{}/detail"


def _pick(row: dict, names: tuple[str, ...], pat: str = "") -> str:
    """칸 이름이 문서와 다를 수 있어 넓게 읽음: 정해 둔 이름 → 이름이 무늬에 맞는 칸"""
    for k in names:
        if str(row.get(k) or "").strip():
            return str(row[k]).strip()
    if pat:
        for k, v in row.items():
            if re.search(pat, k) and str(v or "").strip():
                return str(v).strip()
    return ""


def _clean(t: str) -> str:
    """글 속 태그와 문자 표기(&amp; · &nbsp; · &lt;p&gt; …)를 떼고 한 줄로"""
    for _ in range(2):  # 표기가 두 번 감싸진 글도 있음 (&amp;nbsp;)
        t = re.sub(r"<[^>]+>", " ", html.unescape(t or ""))
    return re.sub(r"\s+", " ", t.replace("\xa0", " ")).strip()


def _around(text: str, name: str, size: int = 2500) -> str:
    """긴 글(여러 나라를 한꺼번에 다룬 정기조정)은 앞부분 + 그 나라 이름 둘레만 AI 에 보냄"""
    if len(text) <= size:
        return text
    i = text.find(name)
    return text[:800] + (" … " + text[max(0, i - 600):i + 1100] if i >= 800 else text[800:size])


HISTORY_V = 3  # 읽는 방식을 고치면 올림 → 그날 이미 받았어도 다시 받음


def _history_row(row: dict) -> dict:
    """여행경보 조정 글 한 줄 → {title, at(YYYY-MM-DD), text(본문 앞부분), url}"""
    text = _clean(_pick(row, ("txt_origin_cn",), r"txt|cn$|content")) or _clean(_pick(row, ("html_origin_cn",), r"html"))
    at = re.sub(r"[^0-9]", "", _pick(row, ("wrt_dt", "written_dt", "reg_dt"), r"dt$|date"))[:8]
    aid = next((m.group(0) for v in row.values() for m in [re.fullmatch(r"ATC\d{6,}", str(v or "").strip())] if m), "")  # 글 번호 칸만 (첨부 주소 속 번호는 다른 글일 수 있음)
    return {"title": _clean(_pick(row, ("title", "ttl", "sj"), r"title|subject"))[:120], "at": f"{at[:4]}-{at[4:6]}-{at[6:8]}" if len(at) == 8 else "",
            "text": text[:6000], "url": HISTORY_PAGE.format(aid) if aid else ""}


def _get_retry(get, url: str, params: dict, until: float, waits=(2, 5, 10, 20)):
    """공공데이터포털은 연결을 자주 끊음(2026-12-24) → 연결 끊김·지연·429·5xx 는 간격을 늘려 다시 (until 시각까지만)"""
    for w in (*waits, None):
        try:
            r = get(url, params=params, timeout=30)
            r.raise_for_status()
            return r
        except (httpx.TransportError, httpx.HTTPStatusError) as e:
            code = e.response.status_code if isinstance(e, httpx.HTTPStatusError) else 0
            if w is None or time.time() + w > until or (code and code != 429 and code < 500):
                raise
            time.sleep(w)


def fetch_history(codes: list[str], get=httpx.get) -> tuple[dict, dict, list]:
    """나라마다 가장 최근 '여행경보 조정' 글(외교부 해외안전여행 공지: 조정 사유가 적힘). 반환: ({나라 코드: 글}, 칸 이름별 값 있는 줄 수, 못 받은 나라)"""
    key = config.MOFA_TRAVEL_KEY
    if not key:
        return {}, {}, []
    keys: dict[str, int] = {}
    until = time.time() + 150  # 포털이 아예 멈춘 날 아침 메일이 늦어지지 않게

    def one(code: str):
        if time.time() > until:
            raise TimeoutError
        q = {"serviceKey": key, "returnType": "JSON", "numOfRows": 100, "pageNo": 1, "cond[country_iso_alp2::EQ]": code}
        j = _get_retry(get, HISTORY_URL, q, until).json()
        rows = _rows(j)
        total = next((int(v) for v in _find(j, "totalCount") if str(v).isdigit()), 0)
        if total > 100:  # 순서를 모르므로 마지막 쪽도 봄
            rows += _rows(_get_retry(get, HISTORY_URL, {**q, "pageNo": (total + 99) // 100}, until).json())
        rows = [x for x in rows if (x.get("country_iso_alp2") or "").upper() == code]
        return code, rows

    def safe(code: str):  # 한 나라가 안 되어도 나머지는 받음
        try:
            return one(code)
        except Exception as e:
            return code, e

    out: dict[str, dict] = {}
    failed: list = []
    with ThreadPoolExecutor(max_workers=2) as ex:
        for code, rows in ex.map(safe, codes):
            if isinstance(rows, Exception):
                failed.append((code, type(rows).__name__))
                continue
            for row in rows:
                for k, v in row.items():
                    if str(v or "").strip():
                        keys[k] = keys.get(k, 0) + 1
            best = max((_history_row(x) for x in rows), key=lambda h: h["at"], default=None)
            if best and best["title"] and best["at"]:
                out[code] = best
    return out, keys, failed


def _find(j, name: str) -> list:
    if isinstance(j, dict):
        return ([j[name]] if name in j else []) + [x for v in j.values() for x in _find(v, name)]
    if isinstance(j, list):
        return [x for v in j for x in _find(v, name)]
    return []


# ---------- 2) USGS 지진 ----------
USGS_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson"


QUAKE_MIN = 5.5  # 이보다 작은 지진은 저장하지 않음 (assets/geo.js QUAKE_MIN 과 같게)


def fetch_quakes(tg, get=httpx.get) -> list[dict]:
    if not tg:
        return []
    r = get(USGS_URL, timeout=30)
    r.raise_for_status()
    out = []
    for f in r.json().get("features", []):
        co = (f.get("geometry") or {}).get("coordinates", [None, None])
        lng, lat = co[:2]
        depth = co[2] if len(co) > 2 and co[2] is not None else None
        p = f.get("properties") or {}
        if lat is None or lng is None or p.get("mag") is None or float(p["mag"]) < QUAKE_MIN:
            continue
        d, code = min((_km((lat, lng), ll), c) for ll, c in tg)
        if d > QUAKE_KM:  # 사업지·수원국에서 먼 지진은 뺌
            continue
        out.append({"id": f"usgs-{f.get('id')}", "type": "quake", "country": code, "lat": round(lat, 3), "lng": round(lng, 3),
                    "mag": round(float(p["mag"]), 1), "title": f"규모 {float(p['mag']):.1f} 지진 · {p.get('place') or ''}".strip(),
                    "url": p.get("url") or "", "at_ms": int(p.get("time") or 0), "source": "USGS", "dist_km": round(d),
                    **({"depth": round(float(depth))} if depth is not None else {})})
    return out


# ---------- 2-1) GDACS (UN·EU 재난 경보, 키 없음) ----------
# 태풍·홍수·화산·산불의 공식 경보 등급(초록·주황·빨강). 주황·빨강만 받음. 지진은 USGS 로 따로(진도 계산), 가뭄은 기간이 길고 범위가 넓어 뺌
GDACS_URL = "https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH"
GDACS_TYPE = {"TC": "storm", "FL": "flood", "VO": "volcano", "WF": "fire"}
GDACS_KO = {"Red": "빨강", "Orange": "주황"}
GDACS_DAYS = 30


def _iso_ms(t: str) -> int:
    try:
        return int(datetime.fromisoformat(str(t)[:19]).replace(tzinfo=timezone.utc).timestamp() * 1000)
    except ValueError:
        return 0


def fetch_gdacs(tg, get=httpx.get) -> list[dict]:
    if not tg:
        return []
    now = datetime.now(timezone.utc)
    codes = {c for _, c in tg}
    r = get(GDACS_URL, params={"eventlist": ";".join(GDACS_TYPE), "alertlevel": "orange;red",
                               "fromdate": (now - timedelta(days=GDACS_DAYS * 3)).strftime("%Y-%m-%d"), "todate": now.strftime("%Y-%m-%d")}, timeout=40)
    r.raise_for_status()
    out = []
    for f in r.json().get("features") or []:
        p, g = f.get("properties") or {}, f.get("geometry") or {}
        kind, lvl = GDACS_TYPE.get(p.get("eventtype")), p.get("alertlevel")
        co = g.get("coordinates") or []
        if not kind or lvl not in GDACS_KO or g.get("type") != "Point" or len(co) < 2:
            continue
        lng, lat = float(co[0]), float(co[1])
        at = _iso_ms(p.get("todate") or p.get("fromdate"))
        if at < (now - timedelta(days=GDACS_DAYS)).timestamp() * 1000:  # 오래전에 시작했어도 최근까지 이어진 사건은 남김
            continue
        d, code = min((_km((lat, lng), ll), c) for ll, c in tg)
        far = d > QUAKE_KM
        if far:
            # 태풍은 '마지막 위치' 한 점으로만 와서 지나온 나라가 멀어 보임 → GDACS 가 적은 영향 국가에 사업 나라가 있으면 참고로 남김 (거리 규칙·등급에는 안 넣음)
            hit = [a.get("iso2") for a in (p.get("affectedcountries") or []) if isinstance(a, dict)]
            code = next((c for c in hit if c in codes), None)
            if not code:
                continue
        sev = p.get("severitydata") if isinstance(p.get("severitydata"), dict) else {}
        url = (p.get("url") or {}).get("report", "") if isinstance(p.get("url"), dict) else ""
        out.append({"id": f"gdacs-{p.get('eventtype')}-{p.get('eventid')}", "type": kind, "country": code, "lat": round(lat, 3), "lng": round(lng, 3),
                    "title": " ".join(f"GDACS {GDACS_KO[lvl]} 경보 · {p.get('name') or p.get('eventname') or ''}{' (영향 국가 기준)' if far else ''}".split())[:140],
                    "note": str(sev.get("severitytext") or "")[:120], "url": url, "at_ms": at,
                    "source": "GDACS", "gdacs": lvl, "dist_km": round(d), **({"country_level": True} if far else {})})
    return out


# ---------- 2-2) WHO 감염병 발생 소식 (Disease Outbreak News, 키 없음) ----------
# 좌표 없이 나라 단위로 옴 → 그 나라 가운데에 표시하고, 등급은 '같은 나라 사업' 기준 (assets/geo.js GEO_RULES country 규칙)
WHO_URL = "https://www.who.int/api/news/diseaseoutbreaknews"
WHO_DAYS = 90
WHO_ALIAS = {"Viet Nam": "VN", "Lao People's Democratic Republic": "LA", "United Republic of Tanzania": "TZ", "Türkiye": "TR",
             "Turkiye": "TR", "Republic of Korea": "KR", "Bolivia (Plurinational State of)": "BO", "Kyrgyz Republic": "KG"}


def who_countries(title: str) -> list[str]:
    t = title or ""
    out = [c for name, c in WHO_ALIAS.items() if name in t]
    out += [c for c, v in COUNTRY.items() if re.search(rf"\b{re.escape(v[1])}\b", t) and c not in out and c != "KR"]
    return out


def fetch_who(get=httpx.get) -> list[dict]:
    r = get(WHO_URL, params={"$top": 40, "$orderby": "PublicationDate desc", "$select": "Title,PublicationDate,ItemDefaultUrl,DonId"}, timeout=40)
    r.raise_for_status()
    since = int((datetime.now(KST) - timedelta(days=WHO_DAYS)).timestamp() * 1000)
    out = []
    for v in r.json().get("value") or []:
        ms = _iso_ms(v.get("PublicationDate"))
        if ms < since:
            continue
        title = str(v.get("Title") or "")
        for code in who_countries(title):
            c = COUNTRY[code]
            out.append({"id": f"who-{v.get('DonId') or str(v.get('ItemDefaultUrl') or '').strip('/')}-{code}", "type": "disease", "country": code,
                        "lat": c[2], "lng": c[3], "country_level": True, "title": f"WHO 발표 · {title}"[:140],
                        "url": "https://www.who.int/emergencies/disease-outbreak-news/item" + str(v.get("ItemDefaultUrl") or ""),
                        "at_ms": ms, "source": "WHO"})
    return out


# ---------- 3) 뉴스 이벤트 ----------
def _ms(pub: str) -> int:
    if not pub:
        return 0
    try:
        return int(datetime.fromisoformat(pub[:10]).replace(tzinfo=KST).timestamp() * 1000)
    except ValueError:
        try:
            return int(parsedate_to_datetime(pub).timestamp() * 1000)
        except Exception:
            return 0


def _desc(it: dict) -> str:
    """검색 결과의 요약문(본문 앞부분). 제목을 되풀이한 것(Google 뉴스)은 쓸모가 없어 뺌"""
    s, title = " ".join((it.get("snippet") or "").split()), (it.get("title") or "").strip()
    if not s or (title and title[:20] in s and len(s) < len(title) + 40):
        return ""
    return s[:DESC_LEN]


def news_events(codes: list[str], gnews=news.google_news, naver=news.naver_news) -> tuple[list[dict], int]:
    out, seen, errors = [], {}, 0
    since = int((datetime.now(KST) - timedelta(days=NEW_DAYS)).timestamp() * 1000)  # 새로 넣는 것은 최근 기사만 (보관은 KEEP_DAYS)
    codes = [c for c in codes if c in COUNTRY and c != "KR"]

    names = [v[0] for v in COUNTRY.values()]
    longer = {n: [m for m in names if n in m and m != n] for n in names}
    longer = {n: v for n, v in longer.items() if v}

    def fetch(code):
        name, items, bad = COUNTRY[code][0], [], 0
        try:
            items += gnews(f"{name} ({' OR '.join(NEWS_QUERY_WORDS + CRIME_QUERY_WORDS)}) when:{NEW_DAYS}d", "ko", 30)  # 오래된 기사·칼럼이 섞이지 않게 최근 기간만
        except Exception:
            bad += 1
        try:
            if news.naver_enabled():
                items += naver(" | ".join(f"{name} {w}" for w in NEWS_QUERY_WORDS[:6]), 20, "date")
        except Exception:
            bad += 1
        try:
            if news.naver_enabled():
                items += naver(" | ".join(f"{name} {w}" for w in CRIME_QUERY_WORDS), 20, "date")
        except Exception:
            bad += 1
        return items, bad

    with ThreadPoolExecutor(max_workers=4) as ex:  # 나라별 검색을 동시에 (Google 호출 간격은 news 쪽에서 지킴)
        fetched = list(ex.map(fetch, codes))
    for code, (items, bad) in zip(codes, fetched):
        name = COUNTRY[code][0]
        errors += bad
        for it in items:
            title = it.get("title") or ""
            if name not in title:  # 나라 이름이 제목에 없으면 다른 나라 이야기일 가능성이 큼
                continue
            if all(any(lg in title[max(0, m.start() - 6):m.end() + 6] for lg in longer.get(name, ())) for m in re.finditer(re.escape(name), title)) and longer.get(name):
                continue  # 더 긴 나라 이름의 일부로만 나옴 (인도 ↔ 인도네시아 · 기니 ↔ 파푸아뉴기니 · 말리 ↔ 소말리아)
            kind = classify(title)
            ms = it.get("published_ms") or _ms(it.get("published_at") or "")  # 발행 시각까지 (예전: 날짜만 읽어 모두 00:00)
            key = title.replace(" ", "")[:40]
            if not kind or ms < since:
                continue
            if key in seen:  # 같은 기사를 두 곳에서 받았으면 요약문이 있는 쪽 것을 실어 둠
                if not seen[key].get("desc") and _desc(it):
                    seen[key]["desc"] = _desc(it)
                continue
            # 자리는 제목 속 도시 이름으로. 없으면 나라 단위로 두고, AI 판정 때 지명을 받으면 그때 옮김 (예전: 나라 한가운데 둘레에 임의로 찍어 거리 근거가 엉뚱했음)
            ev = {"id": "news-" + hashlib.md5((it.get("url") or title).encode()).hexdigest()[:12], "type": kind, "country": code,
                  "title": title[:140], "url": it.get("url") or "", "at_ms": ms,
                  "source": f"{it.get('via') or '뉴스'} · {it.get('source_name') or ''}".strip(" ·")}
            if _desc(it):
                ev["desc"] = _desc(it)
            if it.get("published_ms"):
                ev["timed"] = True
            _place_event(ev)
            seen[key] = ev
            out.append(ev)
    return out, errors


def alert_log(prev: dict, alerts: dict, codes: list[str], now_ms: int | None = None) -> list[dict]:
    """여행경보가 바뀐 기록 (최근 30일, 사업이 있는 나라만). 화면의 '최근 7일 달라진 것'에 씀.
    k: base(나머지 지역 단계) · level(가장 높은 지역 단계) · special(특별여행주의보 1 발령 / 0 해제)"""
    now_ms = now_ms or int(time.time() * 1000)
    log_ = [x for x in (prev.get("alert_log") or []) if now_ms - (x.get("at_ms") or 0) <= 30 * 86400e3]
    old = prev.get("alerts") or {}
    sp = lambda a: 1 if (a.get("special") and "special_partial" in a) else 0
    for c in codes:
        o, n = old.get(c), alerts.get(c)
        if not o or not n:  # 처음 받는 나라는 비교할 것이 없음
            continue
        for k in ("base", "level"):
            ov, nv = int(o.get(k) or 0), int(n.get(k) or 0)
            if ov != nv:
                log_.append({"c": c, "k": k, "from": ov, "to": nv, "at_ms": now_ms})
                break  # 나머지 지역 단계가 바뀌었으면 그것만 적음
        if sp(o) != sp(n) and "special_partial" in o:  # 예전 저장본(발령 여부를 잘못 적던 때)과는 비교하지 않음
            log_.append({"c": c, "k": "special", "from": sp(o), "to": sp(n), "at_ms": now_ms})
    return log_[-100:]


def update(projects: list[dict] | None = None, get=httpx.get, gnews=news.google_news, naver=news.naver_news) -> dict:
    """meta/geo 갱신. 반환: 건수 요약 (공개 로그용)"""
    projects = projects if projects is not None else store.all_docs("projects")
    projects = [p for p in projects if p.get("status") != "done"]  # 완료한 사업은 뺌
    codes = sorted({p.get("country") for p in projects if p.get("country")})
    tg = targets(projects)
    prev_snap = store.db().collection("meta").document("geo").get()
    prev = (prev_snap.to_dict() or {}) if prev_snap.exists else {}
    doc, res = {"updated_at": store.now_str()}, {"countries": len(codes)}

    # 출처마다 따로 받아 오므로 동시에 요청 (결과 처리는 아래에서 예전 순서 그대로)
    ex = ThreadPoolExecutor(max_workers=5)
    f_alerts, f_quakes, f_gdacs, f_who = ex.submit(fetch_alerts, get), ex.submit(fetch_quakes, tg, get), ex.submit(fetch_gdacs, tg, get), ex.submit(fetch_who, get)
    f_news = ex.submit(news_events, codes, gnews, naver)
    # 여행경보 조정 글은 하루 한 번만 받음 (그 뒤 실행은 저장본 그대로)
    today = datetime.now(KST).strftime("%Y-%m-%d")
    f_hist = ex.submit(fetch_history, [c for c in codes if c != "KR"], get) if (prev.get("alert_notes_at") or "")[:10] != today or prev.get("alert_notes_v") != HISTORY_V else None
    ex.shutdown(wait=False)
    if f_hist:
        try:
            notes, hkeys, hfail = f_hist.result()
            res["alert_notes"], res["alert_note_keys"] = len(notes), hkeys
            if hfail:
                res["alert_notes_failed"] = {"n": len(hfail), "types": sorted({t for _, t in hfail})}
            if notes or hkeys:
                # 조정 사유 한 줄: 같은 글에서 이미 받은 것은 다시 묻지 않음 (글이 바뀐 나라만 AI 에)
                old = prev.get("alert_notes") or {}
                for c, n in notes.items():
                    o = old.get(c) or {}
                    if o.get("why") is not None and (o.get("title"), o.get("at")) == (n["title"], n["at"]):
                        n["why"] = o["why"]
                ask = [c for c, n in notes.items() if "why" not in n and n["text"]]
                if ask:
                    from . import analyzer as _aw
                    got = _aw.alert_whys([{"country": COUNTRY[c][0], "title": notes[c]["title"], "text": _around(notes[c]["text"], COUNTRY[c][0])} for c in ask])
                    for i, c in enumerate(ask):
                        if got and i in got:
                            notes[c]["why"] = got[i]
                    res["alert_whys"] = sum(1 for c in ask if notes[c].get("why"))
                for n in notes.values():
                    n["text"] = n["text"][:400]
                notes = {**{c: old[c] for c, _ in hfail if c in old}, **notes}  # 못 받은 나라는 저장본 그대로
                doc["alert_notes"] = notes
                if not hfail:  # 못 받은 나라가 있으면 다음 실행에서 다시
                    doc["alert_notes_at"], doc["alert_notes_v"] = store.now_str(), HISTORY_V
        except Exception as e:
            res["alert_notes"] = f"오류 {type(e).__name__}"
    try:
        alerts = f_alerts.result()
        if alerts:
            doc["alerts"], doc["alerts_at"] = alerts, store.now_str()
            doc["alert_log"] = alert_log(prev, alerts, codes)
            res["alert_changes"] = sum(1 for x in doc["alert_log"] if x.get("at_ms", 0) >= time.time() * 1000 - 60e3)
        res["alerts"] = len(alerts) if alerts else ("키 없음" if not config.MOFA_TRAVEL_KEY else 0)
    except Exception as e:
        res["alerts"] = f"오류 {type(e).__name__}"
    try:
        quakes = f_quakes.result()
        res["quakes"] = len(quakes)
    except Exception as e:
        quakes, res["quakes"] = [], f"오류 {type(e).__name__}"
    try:
        gd = f_gdacs.result()
        res["gdacs"] = len(gd)
    except Exception as e:
        gd, res["gdacs"] = [], f"오류 {type(e).__name__}"
    try:
        who = [e for e in f_who.result() if e["country"] in codes]
        res["who"] = len(who)
    except Exception as e:
        who, res["who"] = [], f"오류 {type(e).__name__}"
    # WHO 제목(영어)은 한국어 한 줄로 옮겨 보여 줌: 한 번 옮긴 것은 저장본에서 다시 쓰고 새 것만 AI 에 맡김 (실패하면 영어 그대로, 다음에 다시)
    if who:
        from . import analyzer as _an
        done = {e["id"]: e for e in prev.get("events") or [] if e.get("ko") and e.get("source") == "WHO"}
        fresh = sorted({e["title"] for e in who if e["id"] not in done})
        tr = _an.ko_titles([t.replace("WHO 발표 · ", "", 1) for t in fresh]) if fresh else None
        ko_by = {t: tr[i] for i, t in enumerate(fresh) if tr and tr.get(i)}
        for e in who:
            if e["id"] in done:
                e.update(title=done[e["id"]]["title"], title_en=done[e["id"]].get("title_en") or e["title"], ko=True)
            elif e["title"] in ko_by:
                e.update(title_en=e["title"], title=f"WHO 발표 · {ko_by[e['title']]}"[:140], ko=True)
        res["who_ko"] = sum(1 for e in who if e.get("ko"))
    evs, errs = f_news.result()
    res["news"], res["news_errors"] = len(evs), errs
    res["google"] = news.google_state()
    if evs or not errs:
        doc["news_at"] = store.now_str()

    # 지난 이벤트와 합치기 (1년 지난 것은 버림). 이미 AI가 판정한 뉴스는 그 결과를 그대로 둠
    since = int((datetime.now(KST) - timedelta(days=KEEP_DAYS)).timestamp() * 1000)
    merged = {e["id"]: e for e in prev.get("events") or [] if (e.get("at_ms") or 0) >= since}
    rejected = list(prev.get("rejected") or [])  # AI가 '사업에 영향 없음'으로 본 기사 id (다시 판정하지 않음)
    rej = set(rejected)
    # 담당자 판단 (수원국 화면의 ✓ 관련 있음 / ✕ 관련 없음 → meta/geo_reviews.r{이벤트 id: {s ok|no, reason, title, country, at}})
    rv_snap = store.db().collection("meta").document("geo_reviews").get()
    reviews = ((rv_snap.to_dict() or {}) if rv_snap.exists else {}).get("r") or {}
    rv_no = {i for i, v in reviews.items() if (v or {}).get("s") == "no"}
    rv_ok = {i for i, v in reviews.items() if (v or {}).get("s") == "ok"}
    by_at = sorted(((v.get("at") or "", v) for v in reviews.values() if isinstance(v, dict) and v.get("title")), key=lambda x: x[0], reverse=True)
    examples = {"no": [{"title": v["title"], "country": (COUNTRY.get(v.get("country")) or [v.get("country") or ""])[0], "reason": v.get("note") or v.get("reason") or ""} for _, v in by_at if v.get("s") == "no"][:30],
                "ok": [{"title": v["title"], "country": (COUNTRY.get(v.get("country")) or [v.get("country") or ""])[0]} for _, v in by_at if v.get("s") == "ok"][:20]}
    res["reviews"] = {"ok": len(rv_ok), "no": len(rv_no)}
    from . import analyzer
    merged.update({e["id"]: e for e in quakes + gd + who})
    for e in evs:
        if e["id"] in merged and e.get("timed"):
            merged[e["id"]]["at_ms"] = e["at_ms"]  # 날짜만 저장돼 있던 것(00:00)에 발행 시각을 채움
        e.pop("timed", None)
        if e["id"] not in rej and e["id"] not in rv_no and not (merged.get(e["id"]) or {}).get("ai"):
            merged[e["id"]] = e
        elif e.get("desc") and e["id"] in merged and (merged[e["id"]].get("ai_v") or 1) < analyzer.EVENT_AI_V and e["id"] not in rv_ok:
            merged[e["id"]]["desc"] = e["desc"]  # 다시 판정할 것: 요약문만 빌려 줌
    for i in rv_no:  # 관련 없음으로 처리한 것은 뺌 (공식 자료 포함)
        merged.pop(i, None)
    # 예전 방식으로 저장된 뉴스 사건(자리 표시 loc 가 없음 = 나라 한가운데 둘레에 임의로 찍힌 것일 수 있음)은 자리를 다시 잡음
    for e in merged.values():
        if str(e.get("id", "")).startswith("news-") and not e.get("loc"):
            _place_event(e)
    res["located"] = sum(1 for e in merged.values() if e.get("loc") == "city")
    res["noloc"] = sum(1 for e in merged.values() if e.get("noloc"))
    # 최종 판정은 AI: 단어로 잡은 뉴스 가운데 아직 판정하지 않은 것 (한 번에 최근 60건까지, 나머지는 다음 실행에)
    # 예전 지침으로 판정한 것(ai_v 가 낮음)도 한 번 다시 판정
    # 담당자가 '관련 있음'으로 확인한 것은 다시 판정하지 않음
    todo = sorted((e for e in merged.values() if str(e.get("id", "")).startswith("news-") and e["id"] not in rv_ok
                   and (not e.get("ai") or (e.get("ai_v") or 1) < analyzer.EVENT_AI_V)), key=lambda e: -(e.get("at_ms") or 0))[:60]
    if todo:
        ymd = lambda e: datetime.fromtimestamp((e.get("at_ms") or 0) / 1000, KST).strftime("%Y-%m-%d")
        cn = lambda e: (COUNTRY.get(e.get("country")) or [e.get("country")])[0]
        # 같은 사건 묶기용: 이미 판정이 끝난 최근 10일 이벤트 (이번에 판정할 것은 뺌)
        todo_ids, recent = {e["id"] for e in todo}, int((datetime.now(KST) - timedelta(days=10)).timestamp() * 1000)
        known = sorted((e for e in merged.values() if e["id"] not in todo_ids and (e.get("at_ms") or 0) >= recent and (e.get("ai") or not str(e["id"]).startswith("news-"))),
                       key=lambda e: -(e.get("at_ms") or 0))[:60]
        res["with_desc"] = sum(1 for e in todo if e.get("desc"))
        verdict = analyzer.judge_events([{"title": e.get("title"), "country": cn(e), "date": ymd(e), "desc": e.get("desc") or ""} for e in todo],
                                        known=[{"title": e.get("title"), "country": cn(e), "date": ymd(e)} for e in known], examples=examples)
        kept = dropped = dropped2 = same_n = 0
        for i, e in enumerate(todo):
            v = (verdict or {}).get(i)
            if not v:
                continue  # 판정을 못 받은 것은 단어 분류 그대로 두고 다음에 다시
            if not v["affects"]:
                merged.pop(e["id"], None)
                rejected.append(e["id"])
                dropped += 1
                dropped2 += 1 if v.get("reviewed_out") else 0
            else:
                e.update(ai=True, ai_v=analyzer.EVENT_AI_V, note=v["note"], **({"type": v["type"]} if v["type"] in analyzer.EVENT_TYPES else {}))
                _place_event(e, v.get("place") or "")  # AI 가 제목·요약문에서 읽은 지명으로 자리를 다시 잡음
                e.pop("desc", None)
                kept += 1
        # 같은 사건: 대표(root) 이벤트 id 를 same 에 적음 → 화면이 하나로 묶어 보여 줌 (나라가 같을 때만)
        for i, e in enumerate(todo):
            v = (verdict or {}).get(i)
            if not v or not v["affects"] or not v.get("same"):
                continue
            kind, n = v["same"]
            tgt = known[n] if kind == "K" else todo[n]
            if tgt["id"] not in merged or tgt["id"] == e["id"] or tgt.get("country") != e.get("country"):
                continue
            root = tgt.get("same") or tgt["id"]
            if root != e["id"]:
                e["same"] = root
                same_n += 1
        res["ai_kept"], res["ai_dropped"], res["ai_dropped_review"], res["ai_same"] = kept, dropped, dropped2, same_n
        res["ai"] = "ok" if verdict is not None else "판정 못 함(단어 분류 유지)"
    doc["rejected"] = rejected[-800:]
    doc["events"] = sorted(merged.values(), key=lambda e: -(e.get("at_ms") or 0))[:300]
    res["events"] = len(doc["events"])
    store.update("meta", "geo", doc)
    if doc.get("alerts"):
        try:  # 위 저장은 '합쳐 쓰기'라 나라별 칸에 예전 값(잘못 적힌 special 등)이 남음 → 여행경보 칸은 통째로 바꿔 씀
            store.db().collection("meta").document("geo").update({"alerts": doc["alerts"]})
        except Exception as e:
            log.warning("여행경보 칸 바꿔 쓰기 실패: %s", type(e).__name__)
    return res
