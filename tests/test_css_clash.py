"""새 화면 조각의 클래스 이름이 높이가 고정된 기존 규칙과 겹치지 않는지 (겹치면 내용이 아래 영역 위로 넘친다)."""
import pathlib
import re
import unittest

STATIC = pathlib.Path(__file__).resolve().parent.parent / "static"
FIXED_OK = {"gicon"}    # 크기가 정해진 아이콘 칸


class CssClash(unittest.TestCase):
    def test_blocks_have_no_fixed_height(self):
        css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
        fixed = {m[1] for m in re.finditer(r"(?m)^\.([\w-]+)\s*\{([^}]*)\}", css) if re.search(r"(?<![\w-])height:\s*\d+px", m[2])}
        self.assertIn("stat", fixed)
        for name in ("usage.js", "upgrade.js", "advice.js", "recommend.js", "buildlist.js", "inventory.js", "farm.js", "howto.js", "trust.js", "pool.js"):
            src = (STATIC / "js" / name).read_text(encoding="utf-8")
            used = {c for s in re.findall(r'h\("(?:section|article|header|details|table|div|ul|ol|li|dl|p)", \{ class: "([^"]+)"', src) for c in s.split()}
            self.assertEqual(used & fixed - FIXED_OK, set(), name)

    def test_mobile_keeps_recommend_chips(self):
        """좁은 화면에서 .chips 전체를 숨기면 빌드 화면의 모드 탭·필터·캐릭터 칩이 사라진다: 상단 바의 것만 숨긴다."""
        css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
        self.assertNotRegex(css, r"(?m)^\s+\.chips\s*\{\s*display:\s*none")
        self.assertRegex(css, r"\.bar \.chips\s*\{\s*display:\s*none")

    def test_modules_exist_and_import_only_known_files(self):
        """새 화면 조각(farm·howto·trust·pool)이 있고, 모든 모듈의 import 가 실제 파일을 가리킨다 (오타 하나로 화면 전체가 안 뜬다)."""
        js = STATIC / "js"
        names = {p.name for p in js.glob("*.js")}
        self.assertLessEqual({"farm.js", "howto.js", "trust.js", "pool.js"}, names)
        for p in js.glob("*.js"):
            for m in re.finditer(r'(?m)^import [^;]*? from "\./([\w-]+\.js)";', p.read_text(encoding="utf-8")):
                self.assertIn(m[1], names, p.name)

    def test_no_inline_style_or_innerhtml(self):
        """CSP(style-src 'self') 때문에 style 속성 문자열과 innerHTML 을 쓰지 않는다."""
        for name in ("farm.js", "howto.js", "trust.js", "pool.js", "advice.js", "recommend.js", "buildlist.js"):
            src = (STATIC / "js" / name).read_text(encoding="utf-8")
            self.assertNotIn("innerHTML", src, name)
            self.assertNotRegex(src, r'style: "', name)

    def test_wording_memo_not_curator_count(self):
        """위시리스트 지지 단위는 사람 수가 아니다: 화면에 '큐레이터 n/m명'을 쓰지 않는다."""
        for p in (STATIC / "js").glob("*.js"):
            self.assertNotRegex(p.read_text(encoding="utf-8"), r"큐레이터 \$\{[^}]+\}/\$\{[^}]+\}명", p.name)
            self.assertNotRegex(p.read_text(encoding="utf-8"), r"`큐레이터 추천 \(", p.name)

    def test_wording_in_server_strings(self):
        """서버가 만들어 화면에 그대로 나가는 문장(판정 근거 v.r, 대체 이유 why)도 같은 낱말을 쓴다: JS 만 보면 놓친다."""
        for p in (STATIC.parent / "d2").glob("*.py"):
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                code = line.split("#", 1)[0]
                if '"""' in code or not re.search(r'f"|f\'', code):
                    continue                                              # 설명글·주석이 아니라 f-string(화면 문장)만 본다
                self.assertNotRegex(code, r"큐레이터[^\"']*명", f"{p.name}:{i}")
                self.assertNotIn("동등 무기", code, f"{p.name}:{i}")

    def test_review_fixes_stay_fixed(self):
        """검토에서 나온 화면 결함의 회귀 시험 (정적 검사)."""
        js = lambda n: (STATIC / "js" / n).read_text(encoding="utf-8")
        css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
        farm = js("farm.js")
        self.assertNotIn("c.rank || i + 1", farm)                         # 서버 rank 0(출처 조합)을 '1순위'로 찍지 않는다
        self.assertIn('c.rank === 0', farm)
        self.assertNotIn(".wg-combo:first-child", css)                    # 금색 강조는 첫 줄이 아니라 최상위 순위 줄 전부
        self.assertRegex(css, r"\.wg-combo\.top\s*\{")
        self.assertIn('o.best !== "na"', farm)                            # 판정 없는 무기에 '최고 정보 없음'을 붙이지 않는다
        self.assertNotIn("공략이 적은 조합", farm + js("recommend.js"))    # 빌드 전체 특성으로 앱이 짝지은 것을 공략 조합이라 하지 않는다
        self.assertIn("w.choices", farm)                                  # 경이의 선택지 열은 '고정 특성'과 따로
        self.assertRegex(css, r"\.bdetail, \.b-src \{ scroll-margin-top:")   # 고정 상단 바 밑으로 스크롤되지 않게
        self.assertIn("inline: true", js("best.js"))                      # 장비검사(dialog) 안에서는 설명을 줄 아래에 펼친다
        self.assertIn("opts.inline", js("advice.js"))
        self.assertNotIn("disabled: !u.cid", js("item.js"))               # 캐릭터가 없는 직업의 빌드도 열 수 있다
        self.assertIn("ghost", js("recommend.js"))
        self.assertNotIn("표시만 했으니", js("trust.js"))                   # 앱이 칸을 옮기거나 바꾼 항목에 '표시만 했다'고 하지 않는다
        self.assertNotIn("문장 단위로 옮긴", js("howto.js"))                # 제작자 메모는 앱이 간추린 글
        self.assertIn("art_dim", js("advice.js"))                         # DIM 로드아웃에 유물이 있으면 '출처에 유물 없음'이라 하지 않는다
        for name in ("recommend.js", "farm.js"):                          # '공략 지정' 배지는 집계 빌드에서 바뀐다
            self.assertIn("실사용 집계", js(name), name)

    def test_build_list_and_detail_are_separate_screens(self):
        """빌드 화면: 목록(#recommend)과 상세(#build/<id>)가 따로이고, 목록의 행은 새 탭으로도 열리는 실제 링크다 (정적 검사)."""
        js = lambda n: (STATIC / "js" / n).read_text(encoding="utf-8")
        css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
        main, rec, bl, item = js("main.js"), js("recommend.js"), js("buildlist.js"), js("item.js")
        for p in (STATIC / "js").glob("*.js"):                            # 탭·문구의 이름은 "빌드"
            self.assertNotIn("장비 추천", p.read_text(encoding="utf-8"), p.name)
        self.assertRegex(main, r'setView\("recommend"\) \}, "빌드", h\("kbd", null, "R"\)')
        self.assertIn('build: "v-rec"', main)                             # 상세는 목록과 같은 칸에 그린다
        self.assertIn('"build/" + S.build.id', main)
        self.assertIn('VIEWS[v] !== id', main)                            # 같은 칸을 쓰는 두 화면: 이름이 아니라 칸으로 숨긴다
        self.assertIn('S.view === "build") location.hash = "recommend"', main)   # 상세에서 Esc → 목록
        self.assertIn('"/#build/" + encodeURIComponent(id)', bl)          # base href 가 /static/ 이라 절대 주소
        self.assertRegex(bl, r'h\("a", \{ class: "bc-link", href')
        self.assertRegex(bl, r'target: "_blank", rel: "noopener"')
        self.assertIn("sessionStorage", bl)                               # 필터는 세션 동안 유지
        self.assertNotRegex(bl, r"\b(?:side|sum|res|foot|tabs)\.replaceChildren\((?!\.\.\.)")   # replaceChildren 은 null 을 글자로 넣는다: fill() 로
        self.assertIn('location.hash = "build/" + encodeURIComponent(id)', rec)   # 다른 화면에서 여는 경로도 같은 주소
        self.assertIn('"/#build/" + encodeURIComponent(u.id)', item)
        for name in ("bc", "bg", "bs", "bl", "bc-list", "bc-side", "bl-chips", "bl-side"):   # 목록 조각의 높이는 내용이 정한다
            m = re.search(r"(?m)^\." + re.escape(name) + r"\s*\{([^}]*)\}", css)
            self.assertIsNotNone(m, name)
            self.assertNotRegex(m[1], r"(?<![\w-])height:\s*\d+px", name)
        self.assertRegex(css, r"@media \(max-width: 760px\) \{[^@]*\.bc \{ flex-direction: column")   # 좁은 화면: 행의 상태·버튼이 아래 줄로

    def test_motion_is_light_and_gated(self):
        """색·움직임 v3: keyframes 는 transform·opacity·filter·clip-path 만, 움직임 줄이기 존중, 긴 목록은 content-visibility,
        카드 등장은 CSS 가 아니라 JS(사용자 동작 때만) — 실시간 갱신으로 다시 그릴 때마다 재생되지 않게."""
        css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
        frames = list(re.finditer(r"@keyframes ([\w-]+) \{((?:[^{}]*\{[^}]*\})+)\s*\}", css))
        self.assertGreaterEqual(len(frames), 8)
        for m in frames:
            props = set(re.findall(r"([\w-]+)\s*:", m[2]))
            self.assertLessEqual(props, {"transform", "opacity", "filter", "clip-path"}, m[1])
        self.assertIn("@media (prefers-reduced-motion: reduce)", css)
        self.assertRegex(css, r"\.cx-card \{ content-visibility: auto")
        self.assertRegex(css, r"\.bc-list > \.bc \{ content-visibility: auto")
        self.assertNotRegex(css, r"(?m)^\.(?:bc|cx-card|bg|slot|ix-build|copy)(?:,[^{]*)?\s*\{[^}]*\banimation:")
        util = (STATIC / "js" / "util.js").read_text(encoding="utf-8")
        self.assertIn("prefers-reduced-motion: reduce", util)
        for fn in ("export function reveal", "export function enterView", "export function headIn", "export const entering"):
            self.assertIn(fn, util)
        main = (STATIC / "js" / "main.js").read_text(encoding="utf-8")
        self.assertIn('class: "tab-ink"', main)
        self.assertIn("prev !== v", main)                                   # 같은 화면을 다시 그릴 때는 전환 효과 없음
        self.assertIn("if (entering()) reveal(root)", (STATIC / "js" / "tidy.js").read_text(encoding="utf-8"))


    def test_destiny_fixed(self):
        """데스티니 문법으로 고정 (2026-12-19 주인 결정): 스킨 토글·skin.js·data-skin 이 없고, 네온 글로우·유리 효과가 없다."""
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
        main = (STATIC / "js" / "main.js").read_text(encoding="utf-8")
        self.assertFalse((STATIC / "js" / "skin.js").exists())
        self.assertNotIn("skin.js", html)
        for src in (css, main):
            self.assertNotIn("data-skin", src)
            self.assertNotIn("skin-btn", src)
        self.assertNotIn("d2skin", main)
        self.assertNotIn("skinButton", main)
        self.assertNotIn("backdrop-filter", css)                              # 애플 방식 유리 없음
        self.assertIn("/* ===== 데스티니 문법", css)
        v3 = css[css.index("/* ===== 색과 움직임 v3"):]
        self.assertNotRegex(v3, r"text-shadow:[^;]*var\(--(elc|hc|vc|mw|view-c)")   # 색 번짐 글자 빛 없음
        self.assertNotRegex(v3, r"box-shadow:[^;]*(?<![\d.] )\b0 0 [1-9]\d*px")    # 흐린 테두리 빛(0 0 Npx 블러) 없음 — 1px 링(0 0 0 1px)만 허용
        self.assertNotRegex(v3, r"filter:\s*drop-shadow")
        self.assertNotIn("breathe", v3)
        self.assertRegex(css, r"\.cx-card \{ content-visibility: auto")

    def test_colour_ripple(self):
        """고유 색 일렁임: 상세 머리는 결 레이어를 transform 으로 계속 흘리고, 목록 카드 띠는 호버·초점 때만. 움직임 줄이기에서는 멈춘다."""
        css = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
        util = (STATIC / "js" / "util.js").read_text(encoding="utf-8")
        for tok in ("--dur-ripple:", "--dur-ripple-card:", "--grad-prism-flow:", "--grad-prism-band:"):
            self.assertIn(tok, css)
        self.assertRegex(css, r"\.bdetail > \.b-title::after, \.ix-head::after \{[^}]*animation: ripple-flow var\(--dur-ripple\)")
        self.assertRegex(css, r"\.bdetail > \.b-title, \.ix-head \{[^}]*overflow: hidden")           # 결은 머리 밖으로 번지지 않는다
        base = re.search(r"\n\.bc::after, \.cx-card::after, \.ix-build::after, \.bg::after \{([^}]*)\}", css)
        self.assertTrue(base)
        self.assertNotIn("animation", base[1])                               # 평소엔 정지 (카드 수천 장)
        self.assertIn("opacity: 0", base[1])
        self.assertRegex(css, r"\.bc:hover::after[^{]*\{ animation: band-flow-y var\(--dur-ripple-card\)")
        self.assertIn(".bg[data-mix]::after", css)
        rm = css[css.rindex("@media (prefers-reduced-motion: reduce)"):]
        self.assertIn(".bdetail > .b-title::after, .ix-head::after { animation: none; }", rm)
        self.assertIn(".bc::after, .cx-card::after, .ix-build::after, .bg::after { content: none; }", rm)
        self.assertIn('pseudoElement: "::after"', util)


if __name__ == "__main__":
    unittest.main()
