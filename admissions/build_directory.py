#!/usr/bin/env python3
"""Build the Sage Café offline directory from a release ZIP and its handoff Markdown.

Usage: python3 -m admissions.build_directory RELEASE.zip HANDOFF.md directory-data.js
The release is read as data. Nothing from the archive is executed or extracted.
"""
import argparse
import collections
import hashlib
import json
import re
import tempfile
import unicodedata
import zipfile
from pathlib import Path


DIMENSIONS = ("school_rank", "subject_rank", "study_difficulty", "employment_authority", "location")
SCHOOL_CANDIDATES = {"listed", "mext_announced_2027_opening"}
PROGRAM_CANDIDATES = {
    "listed", "capacity_unspecified_in_base_table", "mext_announced_opening",
    "mext_announced_2026_opening", "mext_announced_2027_opening",
}
LINK_LEVELS = {"department_or_major", "faculty", "post_admission_destination"}
SEARCH_SOURCE = "https://github.com/BYVoid/OpenCC/tree/ver.1.1.9/data/dictionary"
# The generated resource distributes a derived search normalization table.
OPENCC_LICENSE = """Apache License
Version 2.0, January 2004
http://www.apache.org/licenses/

TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION

1. Definitions.

"License" shall mean the terms and conditions for use, reproduction, and distribution as defined by Sections 1 through 9 of this document.

"Licensor" shall mean the copyright owner or entity authorized by the copyright owner that is granting the License.

"Legal Entity" shall mean the union of the acting entity and all other entities that control, are controlled by, or are under common control with that entity. For the purposes of this definition, "control" means (i) the power, direct or indirect, to cause the direction or management of such entity, whether by contract or otherwise, or (ii) ownership of fifty percent (50%) or more of the outstanding shares, or (iii) beneficial ownership of such entity.

"You" (or "Your") shall mean an individual or Legal Entity exercising permissions granted by this License.

"Source" form shall mean the preferred form for making modifications, including but not limited to software source code, documentation source, and configuration files.

"Object" form shall mean any form resulting from mechanical transformation or translation of a Source form, including but not limited to compiled object code, generated documentation, and conversions to other media types.

"Work" shall mean the work of authorship, whether in Source or Object form, made available under the License, as indicated by a copyright notice that is included in or attached to the work (an example is provided in the Appendix below).

"Derivative Works" shall mean any work, whether in Source or Object form, that is based on (or derived from) the Work and for which the editorial revisions, annotations, elaborations, or other modifications represent, as a whole, an original work of authorship. For the purposes of this License, Derivative Works shall not include works that remain separable from, or merely link (or bind by name) to the interfaces of, the Work and Derivative Works thereof.

"Contribution" shall mean any work of authorship, including the original version of the Work and any modifications or additions to that Work or Derivative Works thereof, that is intentionally submitted to Licensor for inclusion in the Work by the copyright owner or by an individual or Legal Entity authorized to submit on behalf of the copyright owner. For the purposes of this definition, "submitted" means any form of electronic, verbal, or written communication sent to the Licensor or its representatives, including but not limited to communication on electronic mailing lists, source code control systems, and issue tracking systems that are managed by, or on behalf of, the Licensor for the purpose of discussing and improving the Work, but excluding communication that is conspicuously marked or otherwise designated in writing by the copyright owner as "Not a Contribution."

"Contributor" shall mean Licensor and any individual or Legal Entity on behalf of whom a Contribution has been received by Licensor and subsequently incorporated within the Work.

2. Grant of Copyright License. Subject to the terms and conditions of this License, each Contributor hereby grants to You a perpetual, worldwide, non-exclusive, no-charge, royalty-free, irrevocable copyright license to reproduce, prepare Derivative Works of, publicly display, publicly perform, sublicense, and distribute the Work and such Derivative Works in Source or Object form.

3. Grant of Patent License. Subject to the terms and conditions of this License, each Contributor hereby grants to You a perpetual, worldwide, non-exclusive, no-charge, royalty-free, irrevocable (except as stated in this section) patent license to make, have made, use, offer to sell, sell, import, and otherwise transfer the Work, where such license applies only to those patent claims licensable by such Contributor that are necessarily infringed by their Contribution(s) alone or by combination of their Contribution(s) with the Work to which such Contribution(s) was submitted. If You institute patent litigation against any entity (including a cross-claim or counterclaim in a lawsuit) alleging that the Work or a Contribution incorporated within the Work constitutes direct or contributory patent infringement, then any patent licenses granted to You under this License for that Work shall terminate as of the date such litigation is filed.

4. Redistribution. You may reproduce and distribute copies of the Work or Derivative Works thereof in any medium, with or without modifications, and in Source or Object form, provided that You meet the following conditions:

   1. You must give any other recipients of the Work or Derivative Works a copy of this License; and

   2. You must cause any modified files to carry prominent notices stating that You changed the files; and

   3. You must retain, in the Source form of any Derivative Works that You distribute, all copyright, patent, trademark, and attribution notices from the Source form of the Work, excluding those notices that do not pertain to any part of the Derivative Works; and

   4. If the Work includes a "NOTICE" text file as part of its distribution, then any Derivative Works that You distribute must include a readable copy of the attribution notices contained within such NOTICE file, excluding those notices that do not pertain to any part of the Derivative Works, in at least one of the following places: within a NOTICE text file distributed as part of the Derivative Works; within the Source form or documentation, if provided along with the Derivative Works; or, within a display generated by the Derivative Works, if and wherever such third-party notices normally appear. The contents of the NOTICE file are for informational purposes only and do not modify the License. You may add Your own attribution notices within Derivative Works that You distribute, alongside or as an addendum to the NOTICE text from the Work, provided that such additional attribution notices cannot be construed as modifying the License.

You may add Your own copyright statement to Your modifications and may provide additional or different license terms and conditions for use, reproduction, or distribution of Your modifications, or for any such Derivative Works as a whole, provided Your use, reproduction, and distribution of the Work otherwise complies with the conditions stated in this License.

5. Submission of Contributions. Unless You explicitly state otherwise, any Contribution intentionally submitted for inclusion in the Work by You to the Licensor shall be under the terms and conditions of this License, without any additional terms or conditions. Notwithstanding the above, nothing herein shall supersede or modify the terms of any separate license agreement you may have executed with Licensor regarding such Contributions.

6. Trademarks. This License does not grant permission to use the trade names, trademarks, service marks, or product names of the Licensor, except as required for reasonable and customary use in describing the origin of the Work and reproducing the content of the NOTICE file.

7. Disclaimer of Warranty. Unless required by applicable law or agreed to in writing, Licensor provides the Work (and each Contributor provides its Contributions) on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied, including, without limitation, any warranties or conditions of TITLE, NON-INFRINGEMENT, MERCHANTABILITY, or FITNESS FOR A PARTICULAR PURPOSE. You are solely responsible for determining the appropriateness of using or redistributing the Work and assume any risks associated with Your exercise of permissions under this License.

8. Limitation of Liability. In no event and under no legal theory, whether in tort (including negligence), contract, or otherwise, unless required by applicable law (such as deliberate and grossly negligent acts) or agreed to in writing, shall any Contributor be liable to You for damages, including any direct, indirect, special, incidental, or consequential damages of any character arising as a result of this License or out of the use or inability to use the Work (including but not limited to damages for loss of goodwill, work stoppage, computer failure or malfunction, or any and all other commercial damages or losses), even if such Contributor has been advised of the possibility of such damages.

9. Accepting Warranty or Additional Liability. While redistributing the Work or Derivative Works thereof, You may choose to offer, and charge a fee for, acceptance of support, warranty, indemnity, or other liability obligations and/or rights consistent with this License. However, in accepting such obligations, You may act only on Your own behalf and on Your sole responsibility, not on behalf of any other Contributor, and only if You agree to indemnify, defend, and hold each Contributor harmless for any liability incurred by, or claims asserted against, such Contributor by reason of your accepting any such warranty or additional liability.

END OF TERMS AND CONDITIONS"""
# Character normalization affects search only. Official Japanese and supplied Chinese names survive intact.
# Derived search-only character pairs from OpenCC ver.1.1.9's JPShinjitaiCharacters, JPVariants and TSCharacters.
# Keys cover source characters and alternative inputs landing on the same normalized character.
FOLD_FROM = (
    '並乗乾亀予亜亞仏伝佈併來価侷俁係倉倖備傢傳價儀児兒內円別則創劇動務勝勢區協厤吳呂呉員問啓啟営噹嚮囌図國圏園圓圖堅報場塚塩増壺壽変夢奧妝孫學実宮寢實寫寶'
    '対専專對導屬岡峯島嵐嵗巌巖巣巻師帯帶幟幹広庫廕廚廣張彆彌彥彫彿後復徳応恵悅愛慄態慶應懸戦戰戶戸拠挾捨捲掛揮摂摺據攜攝敎數旂時暦曆曏書曽會朮東査栄桜條棟'
    '棲検楓業極楽榦榮構樂樑樸橋機橫檢檯櫛櫻歐歯歲歳歴歷気氣沖沢浜淵済渋湊湯満溝溫滝滿漢澀澤澱濃濟濱瀧瀨瀬瀰灘灣災為烏焼熱燒營爲牀狹獣獨獸獻現琱環產産甦畫異'
    '畵當療癥発發盤県眞矯硃碕確礎祕禦禪禮稅稜種稲穀穂積窪竃竈竜競築篠粧紀紅納純細組絅経統絵經綜綠綫維網総緑緒線練縄縣縴總繊繋織繩繪繫纖羅羣義習聖聞聯聲聴職'
    '聽脩臨臺與興舎舘芸荘莊華萬葉葯蓮蔭蔵薩薬藍藝藥蘆蘇蘭號術衕衛衝裏裝裡製複覇見視覚親観覺觀計訓記訪設診詠詰誌認語誠課調請諏諫諭識護變豊豐貝財貢貫貴費貿賀'
    '資賜質跡踐踴蹟車軽較輕輪輸轟農辺連週進遊運達遠遺邊郷鄉醜醫醸釀針釧鈴鉄鉅鉾銚錦錶鍋鍼鎌鎭鎮鏡鐮鐵長門開間関閤闆關陣陸陽階際雑雜雲電霊霧靈靜鞦韆韓響頂頃'
    '順須領頭願類風颱飛飯飾養館馬駅駒駿驛體髪髮鬆鬚魚鮮鯨鳥鳩鳳鳴鴎鴨鴻鵰鶉鶴鷗鷹鹽麗麪麫麯麴麵麹麺黃黒齒齣龍龜𡻕'
)
FOLD_TO = (
    '并乘干龟豫亚亚佛传布并来价局俣系仓幸备家传价仪儿儿内圆别则创剧动务胜势区协历吴吕吴员问启启营当向苏图国圈园圆图坚报场冢盐增壶寿变梦奥妆孙学实宫寝实写宝'
    '对专专对导属冈峰岛岚岁岩岩巢卷师带带帜干广库荫厨广张别弥彦雕佛后复德应惠悦爱栗态庆应悬战战户户据挟舍卷挂挥摄折据携摄教数旗时历历向书曾会术东查荣樱条栋'
    '栖检枫业极乐干荣构乐梁朴桥机横检台栉樱欧齿岁岁历历气气冲泽滨渊济涩凑汤满沟温泷满汉涩泽淀浓济滨泷濑濑弥滩湾灾为乌烧热烧营为床狭兽独兽献现雕环产产苏画异'
    '画当疗症发发盘县真矫朱埼确础秘御禅礼税棱种稻谷穗积洼灶灶龙竞筑筿妆纪红纳纯细组䌹经统绘经综绿线维网总绿緖线练绳县纤总纤系织绳绘系纤罗群义习圣闻联声听职'
    '听修临台与兴舍馆艺庄庄华万叶药莲荫藏萨药蓝艺药芦苏兰号术同卫冲里装里制复霸见视觉亲观觉观计训记访设诊咏诘志认语诚课调请诹谏谕识护变丰丰贝财贡贯贵费贸贺'
    '资赐质迹践踊迹车轻较轻轮输轰农边联周进游运达远遗边乡乡丑医酿酿针钏铃铁巨𫓴铫锦表锅针镰镇镇镜镰铁长门开间关合板关阵陆阳阶际杂杂云电灵雾灵静秋千韩响顶顷'
    '顺须领头愿类风台飞饭饰养馆马驿驹骏驿体发发松须鱼鲜鲸鸟鸠凤鸣鸥鸭鸿雕鹑鹤鸥鹰盐丽面面曲曲面曲面黄黑齿出龙龟岁'
)
FOLD_MAP = dict(zip(FOLD_FROM, FOLD_TO))
FOLD_TRANSLATION = str.maketrans(FOLD_MAP)
# Readings transcribed from the National Diet Library's established-name records.
# Each authority record lists the university as its name or its documented Japanese variant.
READING_SOURCE = "https://id.ndl.go.jp/auth/ndlna/"
READINGS = {
    "横浜市立大学": ("よこはましりつだいがく", "00260063"),
    "京都大学": ("きょうとだいがく", "00289990"),
    "慶應義塾大学": ("けいおうぎじゅくだいがく", "00256814"),
    "早稲田大学": ("わせだだいがく", "00257874"),
    "大阪大学": ("おおさかだいがく", "00296951"),
    "東京大学": ("とうきょうだいがく", "00305733"),
    "立命館大学": ("りつめいかんだいがく", "00267202"),
}

# Reference spellings for school-name searches, including names with untranslated kana.
# These are not promoted to the publisher's name_zh field.
SEARCH_NAMES = {
    "お茶の水女子大学": ["御茶水女子大学", "御茶之水女子大学", "御茶水女大"],
    "デジタルハリウッド大学": ["数字好莱坞大学", "数码好莱坞大学", "DHU"],
    "立命館アジア太平洋大学": ["立命馆亚洲太平洋大学", "立命馆亚太大学", "APU"],
    "公立はこだて未来大学": ["公立函馆未来大学", "函馆未来大学"],
    "ノースアジア大学": ["北亚大学", "北亚洲大学"],
    "つくば国際大学": ["筑波国际大学"], "ぐんま未来大学": ["群马未来大学"],
    "アール医療専門職大学": ["阿尔医疗专门职大学"],
    "群馬パース大学": ["群马帕斯大学"], "ものつくり大学": ["制造大学", "物作大学"],
    "こども教育宝仙大学": ["儿童教育宝仙大学"], "グロービス経営大学院大学": ["顾彼思经营大学院大学"],
    "ビジネス・ブレークスルー大学": ["商业突破大学"], "ヤマザキ動物看護大学": ["山崎动物护理大学"],
    "ルーテル学院大学": ["路德学院大学"], "九州ルーテル学院大学": ["九州路德学院大学"],
    "ＬＥＣ東京リーガルマインド大学院大学": ["LEC东京法律思维大学院大学"],
    "グローバルＢｉｚ専門職大学": ["全球商务专门职大学"],
    "ビューティ＆ウェルネス専門職大学": ["美容与健康专门职大学"],
    "フェリス女学院大学": ["菲利斯女学院大学", "费利斯女学院大学"],
    "聖マリアンナ医科大学": ["圣玛丽安娜医科大学"], "かなざわ食マネジメント専門職大学": ["金泽食品管理专门职大学"],
    "コー・イノベーション大学": ["协同创新大学"], "聖隷クリストファー大学": ["圣隶克里斯托弗大学"],
    "愛知みずほ大学": ["爱知瑞穗大学"],
    "びわこリハビリテーション専門職大学": ["琵琶湖康复专门职大学"], "びわこ学院大学": ["琵琶湖学院大学"],
    "びわこ成蹊スポーツ大学": ["琵琶湖成蹊体育大学"], "長浜バイオ大学": ["长滨生物大学", "长滨生物科技大学"],
    "京都ノートルダム女子大学": ["京都圣母女子大学"], "森ノ宮医療大学": ["森之宫医疗大学"],
    "くらしき作陽大学": ["仓敷作阳大学"], "ノートルダム清心女子大学": ["圣母清心女子大学"],
    "エリザベト音楽大学": ["伊丽莎白音乐大学"], "宇部フロンティア大学": ["宇部前沿大学"],
    "聖カタリナ大学": ["圣凯瑟琳大学"], "サイバー大学": ["网络大学"],
    "聖マリア学院大学": ["圣玛利亚学院大学"], "武雄アジア大学": ["武雄亚洲大学"],
    "東京大学": ["东大", "東大", "UTokyo", "Todai"], "京都大学": ["京大", "Kyodai"],
    "北海道大学": ["北大", "Hokudai"], "東北大学": ["东北大"], "大阪大学": ["阪大", "Handai"],
    "九州大学": ["九大", "Kyudai"], "一橋大学": ["一桥", "一橋"], "早稲田大学": ["早大", "早稻田", "早稲田"],
    "慶應義塾大学": ["庆应", "慶應", "庆应大学", "慶応大学", "慶応義塾大学"],
    "東京科学大学": ["东京科学", "Science Tokyo"], "東京海洋大学": ["东京海洋", "海洋大"],
    "立命館大学": ["立命馆", "立命館"], "関西学院大学": ["关西学院", "関学"],
    "関西大学": ["关西大", "関大"], "上智大学": ["Sophia"], "名古屋大学": ["名大"],
}
KANA_SEARCH_WORDS = {
    "リハビリテーション": "康复", "モビリティシステム": "交通系统", "ウェルネススポーツ": "健康体育",
    "キリスト教": "基督教", "テック": "科技", "ハリウッド": "好莱坞", "ファッション": "时尚",
    "イノベーション": "创新", "デザイン": "设计", "セキュリティ": "安全", "アジア": "亚洲",
    "スポーツ": "体育", "データサイエンス": "数据科学", "ビジネス": "商务", "マネジメント": "管理",
    "コミュニケーション": "传播", "コンピュータ": "计算机", "バイオ": "生物", "グローバル": "全球",
    "情報": "信息", "看護": "护理", "福祉": "福利", "子ども": "儿童", "こども": "儿童",
}
PREFECTURES = ("北海道 青森県 岩手県 宮城県 秋田県 山形県 福島県 茨城県 栃木県 群馬県 埼玉県 千葉県 "
               "東京都 神奈川県 新潟県 富山県 石川県 福井県 山梨県 長野県 岐阜県 静岡県 愛知県 三重県 "
               "滋賀県 京都府 大阪府 兵庫県 奈良県 和歌山県 鳥取県 島根県 岡山県 広島県 山口県 "
               "徳島県 香川県 愛媛県 高知県 福岡県 佐賀県 長崎県 熊本県 大分県 宮崎県 鹿児島県 沖縄県").split()


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def unique(values):
    return list(dict.fromkeys(value for value in values if value))


def norm(value):
    return "".join(unicodedata.normalize("NFKC", value or "").split())


def folded(value):
    return norm(value).translate(FOLD_TRANSLATION)


def search_aliases(name):
    if not name:
        return []
    normalized = folded(name)
    using_words = unicodedata.normalize("NFKC", name)
    for ja, zh in KANA_SEARCH_WORDS.items():
        using_words = using_words.replace(ja, zh)
    return [s for s in unique([normalized, folded(using_words)]) if s != name]


def index_by(rows, key):
    result = {row[key]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"Duplicate {key} in input table")
    return result


def check_counts(expected, actual):
    if expected != actual:
        raise ValueError(f"Unexpected release counts: expected {expected}, got {actual}")


def verified_release(path):
    with zipfile.ZipFile(path) as archive:
        filenames = archive.namelist()
        if len(set(filenames)) != len(filenames):
            raise ValueError("Duplicate archive member")
        release = json.loads(archive.read("release.json"))
        if release["schema_version"] != "1.2.0":
            raise ValueError("Unsupported release schema")
        entries = release["entry_points"]
        digests = release["sha256"]
        if set(filenames) - {"release.json"} != set(digests) or set(entries.values()) != set(digests):
            raise ValueError("Incomplete release hash or entry-point manifest")
        for name, expected in digests.items():
            if hashlib.sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError(f"Checksum mismatch for {name}")
        contents = {key: json.loads(archive.read(entries[key])) for key in
                    ("facts", "queue_and_coverage", "directory", "scores")}
    return release, contents


def get_groups(handoff):
    blocks = re.findall(r"^\x60{3}json\s*\n(.*?)^\x60{3}\s*$", handoff, flags=re.MULTILINE | re.DOTALL)
    matches = []
    for block in blocks:
        data = json.loads(block)
        if isinstance(data, list) and data and all("names_ja" in item and "label_zh" in item for item in data):
            matches.append(data)
    if len(matches) != 1:
        raise ValueError("Expected exactly one directory search-group index")
    groups = [{"id": item["id"], "label": item["label_zh"], "names": item["names_ja"],
               "relation": item["relation_zh"]} for item in matches[0]]
    index_by(groups, "id")
    return groups


def school_rows(directory, queue, active_programs):
    for school in directory:
        sid = school["id"]
        coverage = queue[sid]
        official = school["name_ja"]
        old_names = school.get("aliases_ja") or []
        reference = SEARCH_NAMES.get(norm(official), [])
        if not reference:
            reference = SEARCH_NAMES.get(official.strip(), [])
        alternatives = unique(reference + search_aliases(official) + old_names +
                              [alias for old in old_names for alias in search_aliases(old)])
        address = school["headquarters_address_ja"]
        reading, authority = READINGS.get(norm(official), (None, None))
        if reading:
            aliases_kana = "".join(chr(ord(c) + 96) if "ぁ" <= c <= "ゖ" else c for c in reading)
            alternatives = unique([*alternatives, reading, aliases_kana])
        yield {
            "id": sid, "nameJa": official, "nameZh": school.get("name_zh"), "nameEn": school.get("name_en"),
            "aliases": alternatives, "reading": reading, "sector": school["sector"],
            "prefecture": next((pref for pref in PREFECTURES if address.startswith(pref)), None),
            "address": address, "state": school["directory_state"], "homepage": school.get("official_homepage"),
            "admissionsUrl": school.get("admissions_url") or coverage.get("official_portal"),
            "query": coverage.get("discovery_query_ja"), "evidence": school["evidence"],
            "offeringIds": school["verified_offering_ids"],
            "selectable": school["directory_state"] in SCHOOL_CANDIDATES and active_programs[sid] > 0,
            "code": school.get("school_code"), "previousCode": school.get("previous_school_code"),
            "oldNames": old_names, "coverage": school["admissions_coverage"], "totalPrograms": school["department_rows"],
            "campuses": school.get("campus_addresses", []), "ejuEvidence": school.get("eju_discovery_evidence") or [],
            "readingSource": READING_SOURCE + authority if authority else None,
        }


def offering_rows(offerings, units):
    for offering in offerings:
        unit = units[offering["program_id"]]
        yield {
            "id": offering["id"], "schoolId": unit["institution_id"], "programId": unit["id"],
            "year": offering["entry_year"], "month": offering["entry_month"],
            "faculty": unit["faculty_ja"], "department": unit.get("department_ja"), "major": unit.get("major_ja"),
            "route": offering["route_ja"], "round": offering["round"], "roundJa": offering.get("round_ja"),
            "unit": unit.get("admission_unit_ja") or unit.get("major_ja") or unit.get("department_ja") or unit["faculty_ja"],
            "unitKind": unit.get("admission_unit_kind") or ("major" if unit.get("major_ja") else
                                                           "department" if unit.get("department_ja") else "faculty"),
            "url": offering.get("application_url"), "evidence": offering["evidence"], "campus": unit.get("campus_ja"),
            "labelZh": unit["label_zh"], "officialStatus": offering["official_status"],
            "unitEvidence": unit.get("evidence", []),
        }


class Pool:
    """Store repeated score/evidence objects once; write integer references into row tuples."""
    def __init__(self):
        self.rows = []
        self.indices = {}

    def intern(self, value):
        key = compact(value)
        if key not in self.indices:
            self.indices[key] = len(self.rows)
            self.rows.append(value)
        return self.indices[key]


def program_rows(items, schools, offerings, units, name_groups, score_pool):
    for row in items:
        sid = row["institution_id"]
        names = [row.get(k) for k in ("faculty", "department", "major")]
        leaf = next(v for v in reversed(names) if v)
        old = row.get("previous_names") or {}
        old_parts = [value for value in old.values() if isinstance(value, str) and value]
        aliases = old_parts + ["".join(old_parts)] + [a for name in names + old_parts for a in search_aliases(name)]
        if len(old_parts) > 1:
            aliases += search_aliases("".join(old_parts))
        campuses = []
        links = []
        can_star = schools[sid]["selectable"] and row["directory_state"] in PROGRAM_CANDIDATES
        for link in row.get("verified_offering_links", []):
            off = offerings[link["offering_id"]]
            if off["schoolId"] != sid or link["level"] not in LINK_LEVELS:
                raise ValueError(f"Invalid route mapping {row['id']}")
            if off["officialStatus"] != "published" or not can_star:
                raise ValueError(f"Explicit route on inactive record {row['id']}")
            links.append({"offeringId": off["id"], "level": link["level"], "note": link.get("routing_note_zh")})
            if link["level"] != "post_admission_destination" and off["campus"]:
                campuses.append(off["campus"])
            if link["level"] == "department_or_major":
                unit = units[off["programId"]]
                aliases += [unit.get("label_zh"), *unit.get("search_terms", [])]
        place = [row.get("prefecture"), row.get("city")]
        scores = []
        for dim in DIMENSIONS:
            raw = row["scores"][dim]
            value = raw["score_100"]
            if value is not None and (isinstance(value, bool) or not 0 <= value <= 100):
                raise ValueError(f"Invalid {dim} score for {row['id']}")
            scores.append(score_pool.intern(raw))
        yield {
            "id": row["id"], "schoolId": sid, "faculty": names[0], "department": names[1], "major": names[2],
            "field": row["field_zh"], "prefecture": place[0], "city": place[1],
            "locations": row.get("locations") or ([place] if any(place) else []),
            "years": row.get("years"), "mode": row["mode"], "state": row["directory_state"],
            "admissionStatus": row["admission_status"], "selectable": can_star, "aliases": unique(aliases),
            "groups": name_groups.get(norm(leaf), []), "links": links, "scores": scores, "evidence": row["evidence"],
            "previousNames": old or None, "campusNames": unique(campuses), "subjectCategory": row.get("subject_category"),
            "fieldClassifier": row["field_classifier"], "classificationEvidence": row.get("classification_evidence", []),
            "firstYear": row.get("first_year"), "intakeStopYear": row.get("intake_stop_year"), "seats": row.get("seats"),
        }


def js_table(name, records):
    keys = list(records[0])
    if any(list(row) != keys for row in records):
        raise ValueError(f"Inconsistent columns in {name}")
    # Encode a column only when its repeated values outweigh the dictionary itself.
    dictionaries, columns = [], []
    for key in keys:
        values = [record[key] for record in records]
        pool = Pool()
        references = [pool.intern(value) for value in values]
        raw_bytes = len(compact(values).encode())
        encoded_bytes = len(compact(pool.rows).encode()) + len(compact(references))
        if encoded_bytes + 64 < raw_bytes:
            dictionaries.append(pool.rows)
            columns.append(references)
        else:
            dictionaries.append(None)
            columns.append(values)
    body = ",\n".join(compact(row) for row in zip(*columns))
    return f"const {name}=table({compact(keys)},{compact(dictionaries)},[\n{body}\n]);\n"


def build(zip_path, handoff_path):
    release, tables = verified_release(zip_path)
    handoff = handoff_path.read_text(encoding="utf-8-sig")
    if release["release"] not in handoff or release["schema_version"] not in handoff:
        raise ValueError("The handoff does not describe this release")
    facts, queue = tables["facts"], tables["queue_and_coverage"]
    groups = get_groups(handoff)
    name_groups = collections.defaultdict(list)
    for group in groups:
        for name in group["names"]:
            name_groups[norm(name)].append(group["id"])
    sources = {s["id"]: {k: s.get(k) for k in ("title", "url", "issuer", "checked_on")} for s in facts["sources"]}
    scored_rows = tables["scores"]["items"]
    active_programs = collections.Counter(row["institution_id"] for row in scored_rows
                                         if row["directory_state"] in PROGRAM_CANDIDATES)
    schools = list(school_rows(tables["directory"]["items"], index_by(queue["schools"], "institution_id"), active_programs))
    units = index_by(facts["programs"], "id")
    offerings = list(offering_rows(facts["offerings"], units))
    school_index = index_by(schools, "id")
    offering_index = index_by(offerings, "id")
    if set(school_index) != {s["id"] for s in facts["institutions"]}:
        raise ValueError("Directory and admissions school IDs do not match")
    pool = Pool()
    programs = list(program_rows(scored_rows, school_index, offering_index, units, name_groups, pool))
    index_by(programs, "id")
    all_names = {norm(p["major"] or p["department"] or p["faculty"]) for p in programs}
    if not set(name_groups) <= all_names:
        raise ValueError("Handoff search aliases contain program names that are absent from the release")
    counts = release["counts"]
    check_counts([counts["school_rows"], counts["program_rows"], counts["number_of_offerings"], counts["programs_with_verified_links"]],
                 [len(schools), len(programs), len(offerings), sum(bool(p["links"]) for p in programs)])
    for i, dim in enumerate(DIMENSIONS):
        check_counts(counts["scores_present"][dim], sum(pool.rows[p["scores"][i]]["score_100"] is not None for p in programs))
    for item in schools + programs + offerings:
        for ref in item["evidence"]:
            if ref["source_id"] not in sources:
                raise ValueError(f"Unknown evidence in {item['id']}")
    for metric in pool.rows:
        if metric.get("source_id") and metric["source_id"] not in sources:
            raise ValueError(f"Unknown score source: {metric['source_id']}")
    metadata = {
        "release": release["release"], "asOf": release["as_of"], "schemaVersion": release["schema_version"],
        "methodologyVersion": tables["scores"]["methodology_version"], "methods": tables["scores"]["methods_zh"],
        "groups": groups, "sources": sources, "counts": counts, "dimensions": DIMENSIONS, "excluded": queue["excluded_combinations"],
        "foldMap": FOLD_MAP, "normalizationSource": SEARCH_SOURCE, "readingSource": READING_SOURCE,
        "searchNotes": {"aliases": "检索别称包含简体字形、常用简称及参考译称，原包已有的中文名单独保存在 nameZh。",
                        "locations": "专业保留原始市区町村与多校区地点。所在地名称与正式招生单位注明的校区分开记录。"},
        "scoreSources": {
            "school_rank": ["the-japan-2025", "the-world-2027"], "subject_rank": ["the-subject-method"],
            "study_difficulty": ["mext-graduates-duration"], "national_field_only": ["mext-graduates-jobs"],
            "the_outcomes_and_national_field": ["the-japan-2025", "mext-graduates-jobs"],
            "nikkei_school_and_national_field": ["nikkei-employment", "mext-graduates-jobs"], "location": ["census-2025"],
        },
    }
    return ("/* Generated by build_directory.py from checksummed public directory records. */\n"
            + "/* Search character normalization derived from OpenCC 1.1.9, Apache License 2.0.\n"
            + OPENCC_LICENSE + "\n*/\n"
            + "window.SageDirectoryData=(()=>{\n"
            "function table(fields,dictionaries,rows){\n"
            "  return rows.map(cells=>Object.fromEntries(fields.map((key,i)=>[key,dictionaries[i]?dictionaries[i][cells[i]]:cells[i]])));\n"
            "}\n"
            + "const meta=" + compact(metadata) + ";\nconst scoreObjects=" + compact(pool.rows) + ";\n"
            + js_table("schools", schools) + js_table("programs", programs) + js_table("offerings", offerings)
            + "for(const p of programs){p.scores=Object.fromEntries(meta.dimensions.map((dim,i)=>[dim,scoreObjects[p.scores[i]]]));}\n"
            + "return {...meta,schools,programs,offerings};\n})();\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("handoff", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = build(args.zip, args.handoff)
    output = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(result)
        temporary.chmod(0o644)
        temporary.replace(args.output)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
