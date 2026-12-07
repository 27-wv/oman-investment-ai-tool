"""One shared visual theme for the app, the charts and the PDF report.

Colours and fonts are defined here once. `.streamlit/config.toml` holds the same
values for Streamlit's own widgets; `css()` adds the few styles Streamlit's theme
options do not cover. Change a value here (and in config.toml) and every page,
chart and export follows."""

IVORY = "#FAF6EE"      # page background
WHITE = "#FFFFFF"      # cards, forms, chart backgrounds
TEAL = "#07585B"       # primary actions, positive values
TEAL_LIGHT = "#E3EFEE"
INK = "#153438"        # text
INK_SOFT = "#3F5A5E"   # secondary text (kept dark enough to read)
COPPER = "#B65C28"     # small accents
LINE = "#E2D8C6"       # borders on ivory
NEG = "#B3412F"        # negative values
SLATE = "#4E5F8A"      # third series in the cash-flow chart

SERIF = "'Source Serif 4', Georgia, 'Times New Roman', serif"
SANS = "'Source Sans 3', 'Segoe UI', Arial, sans-serif"


def css() -> str:
    return f"""
<style>
.block-container {{padding-top: 2rem; max-width: 1240px;}}
h1, h2, h3, h4 {{font-family: {SERIF} !important; color: {INK};}}
h1 {{font-weight: 700 !important; letter-spacing: -0.01em;}}
[data-testid="stMetric"] {{background: {WHITE}; border: 1px solid {LINE}; border-radius: 10px; padding: 0.7rem 0.9rem;}}
[data-testid="stMetricValue"] {{font-size: 1.5rem; color: {INK};}}
[data-testid="stMetricLabel"] p {{font-size: 0.85rem; color: {INK_SOFT};}}
div[data-testid="stCaptionContainer"], .stCaption {{color: {INK_SOFT} !important;}}
.stTabs [role="tablist"] {{gap: 0.25rem;}}
.stTabs [data-testid="stTab"] {{color: {INK}; padding: 0.45rem 0.8rem;}}
.stTabs [data-testid="stTab"][aria-selected="true"] {{color: {TEAL}; font-weight: 600;}}
.stTabs .react-aria-SelectionIndicator {{background-color: {COPPER};}}
.st-key-runbar {{position: sticky; top: 2.9rem; z-index: 50; background: {IVORY};
   border-bottom: 1px solid {LINE}; padding: 0.4rem 0 0.6rem 0;}}
.badge {{display: inline-block; background: {COPPER}; color: {WHITE}; font-family: {SERIF}; font-weight: 600;
   font-size: 0.92rem; padding: 0.12rem 0.7rem; border-radius: 8px; margin: 0.2rem 0 0.35rem 0;}}
.home-title {{font-family: {SERIF}; font-weight: 700; color: {INK}; font-size: clamp(2.2rem, 4.2vw, 3.6rem);
   line-height: 1.08; margin: 0.6rem 0 0.9rem 0;}}
.home-rule {{width: 64px; height: 3px; background: {COPPER}; margin: 0 0 1rem 0;}}
.home-lead {{font-family: {SERIF}; font-style: italic; font-size: clamp(1.15rem, 1.8vw, 1.55rem); color: {INK};
   line-height: 1.4;}}
.card-title {{font-family: {SERIF}; font-weight: 700; font-size: 1.55rem; line-height: 1.15; color: {INK};
   margin: 0.1rem 0 0.5rem 0;}}
.card-text {{font-size: 1.02rem; color: {INK}; line-height: 1.45;}}
.home-foot {{display: flex; align-items: center; gap: 1rem; margin-top: 1.2rem; color: {INK};
   font-family: {SERIF}; font-style: italic; font-size: 1.05rem;}}
.home-foot::before, .home-foot::after {{content: ""; flex: 1; height: 1px; background: {COPPER}; opacity: 0.55;}}
.home-hero img {{width: 100%; height: auto; display: block; border-radius: 6px;}}
.card-img img {{width: 100%; height: auto; display: block; border-radius: 6px;}}
/* home cards: equal height, buttons aligned along the bottom */
.st-key-cards [data-testid="stHorizontalBlock"] {{align-items: stretch;}}
.st-key-cards [data-testid="stColumn"] > [data-testid="stVerticalBlock"] {{height: 100%;}}
.st-key-cards [data-testid="stColumn"] > [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"] {{flex: 1 1 auto; display: flex;}}
[class*="st-key-card_"] {{background: {WHITE}; border: 1px solid {LINE} !important; border-radius: 14px;
   box-shadow: 0 2px 10px rgba(21, 52, 56, 0.06); height: 100%; padding: 0.9rem 1rem 1rem 1rem;
   display: flex; flex-direction: column;}}
[class*="st-key-card_"] {{flex: 1 1 auto;}}
[class*="st-key-card_"] > [data-testid="stLayoutWrapper"]:has([class*="st-key-go_"]) {{margin-top: auto;}}
[class*="st-key-go_"] button {{min-height: 2.9rem;}}
[class*="st-key-go_"] button p {{font-weight: 700; font-size: 1.08rem;}}
/* ---- project pages: side artwork with thin copper lines (wide screens only) ---- */
.deco {{display: none;}}
@media (min-width: 1024px) {{
  :root {{--mw: clamp(84px, 8vw, 150px);}}
  .deco {{display: block; position: fixed; top: 0; bottom: 0; width: var(--mw); z-index: 0; pointer-events: none;
     background-repeat: no-repeat; background-size: cover; mix-blend-mode: multiply;}}
  .deco-l {{left: 0; background-position: right top; box-shadow: inset -1.5px 0 0 {COPPER};}}
  .deco-r {{right: 0; background-position: left top; box-shadow: inset 1.5px 0 0 {COPPER};}}
  body:has(.deco) .block-container {{max-width: min(1240px, calc(100vw - 2 * var(--mw) - 40px));
     padding-left: 1.6rem; padding-right: 1.6rem;}}
}}
.deco-case1.deco-l {{background-image: url("app/static/img/margin_case1_left.jpg");}}
.deco-case1.deco-r {{background-image: url("app/static/img/margin_case1_right.jpg");}}
.deco-case2.deco-l {{background-image: url("app/static/img/margin_case2_left.jpg");}}
.deco-case2.deco-r {{background-image: url("app/static/img/margin_case2_right.jpg");}}
.deco-new.deco-l {{background-image: url("app/static/img/margin_new_left.jpg");}}
.deco-new.deco-r {{background-image: url("app/static/img/margin_new_right.jpg");}}
/* ---- project information card ---- */
.info-card {{display: flex; gap: 1.1rem; align-items: center; background: #FFFCF7; border: 1px solid {COPPER};
   border-radius: 14px; padding: 0.85rem 1.15rem; color: {INK};}}
.info-card svg {{flex: 0 0 auto; width: 50px; height: 50px;}}
.info-card .info-body {{border-left: 1.5px solid {COPPER}; padding-left: 1.1rem;}}
.info-card .info-h {{font-family: {SERIF}; font-weight: 700; font-size: 1.28rem; margin: 0 0 0.3rem 0; color: {INK};}}
.info-card .info-t {{font-size: 0.96rem; line-height: 1.42; margin: 0;}}
.info-mobile {{display: none;}}
@media (max-width: 640px) {{
  .info-mobile {{display: block; margin-bottom: 0.6rem;}}
  .st-key-infodesk, [data-testid="stColumn"]:has(.st-key-infodesk) {{display: none;}}
  [data-testid="stButtonGroup"] > div {{flex-wrap: wrap;}}
  .info-card svg {{width: 44px; height: 44px;}}
}}
.save-state {{display: inline-flex; align-items: center; gap: 0.4rem; font-size: 0.92rem; color: {INK_SOFT};
   white-space: nowrap;}}
.save-state .dot {{width: 0.6rem; height: 0.6rem; border-radius: 50%; display: inline-block;}}
/* ---- input sections: rounded icon buttons instead of tabs ---- */
.st-key-intabs .stTabs > div:first-child, .st-key-intabs .stTabs > div:first-child > div {{overflow: visible !important;
   width: 100%; max-width: 100%;}}
.st-key-intabs [role="tablist"] {{display: flex; flex-wrap: wrap; gap: 0.45rem; border-bottom: none !important;
   box-shadow: none !important; padding: 0.35rem 0.15rem 0.3rem 0.15rem; overflow: visible; width: 100%;}}
.st-key-intabs [role="tablist"]::after, .st-key-intabs [role="tablist"]::before {{display: none !important;}}
.st-key-intabs .react-aria-SelectionIndicator {{display: none !important;}}
.st-key-intabs [data-testid="stTab"] {{border-radius: 999px; border: 1.3px solid {TEAL}; background: #FFFCF7;
   color: {INK}; padding: 0.34rem 0.85rem; min-height: 2.35rem; margin: 0; display: inline-flex; align-items: center;
   flex: 0 0 auto; white-space: nowrap;}}
.st-key-intabs [data-testid="stTab"] p {{font-size: 0.93rem; margin: 0; color: {INK};}}
.st-key-intabs [data-testid="stTab"] p span[role="img"] {{font-size: 1.15rem; margin-right: 0.15rem; vertical-align: -0.2rem !important;}}
.st-key-intabs [data-testid="stTab"]:hover {{background: {TEAL_LIGHT};}}
.st-key-intabs [data-testid="stTab"][aria-selected="true"], .st-key-intabs [data-testid="stTab"][aria-selected="true"]:hover {{
   background: {TEAL}; border-color: {TEAL};}}
.st-key-intabs [data-testid="stTab"][aria-selected="true"] p,
.st-key-intabs [data-testid="stTab"][aria-selected="true"] p span {{color: {WHITE} !important; font-weight: 600;}}
.st-key-intabs [data-testid="stTab"]:focus-visible, .st-key-intabs [data-testid="stTab"][data-focus-visible="true"] {{
   outline: 3px solid {COPPER} !important; outline-offset: 2px;}}
.st-key-intabs [role="tabpanel"] {{padding-top: 0.9rem;}}
</style>
"""
