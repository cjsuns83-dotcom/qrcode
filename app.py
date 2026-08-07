"""Multiple URL → QR code generator (Streamlit)."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import qrcode
import streamlit as st
from PIL import Image, ImageColor, ImageDraw, ImageFont
from qrcode.constants import ERROR_CORRECT_H, ERROR_CORRECT_L, ERROR_CORRECT_M, ERROR_CORRECT_Q
from qrcode.image.styledpil import StyledPilImage
from qrcode.image.styles.colormasks import SolidFillColorMask
from qrcode.image.styles.moduledrawers.pil import (
    CircleModuleDrawer,
    GappedSquareModuleDrawer,
    HorizontalBarsDrawer,
    RoundedModuleDrawer,
    SquareModuleDrawer,
    VerticalBarsDrawer,
)

FONT_CANDIDATES = [
    Path(r"C:\Windows\Fonts\malgunbd.ttf"),
    Path(r"C:\Windows\Fonts\malgun.ttf"),
    Path(r"C:\Windows\Fonts\arialbd.ttf"),
    Path(r"C:\Windows\Fonts\arial.ttf"),
    Path("/System/Library/Fonts/AppleSDGothicNeo.ttc"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]

ERROR_LEVELS = {
    "L (~7%)": ERROR_CORRECT_L,
    "M (~15%)": ERROR_CORRECT_M,
    "Q (~25%)": ERROR_CORRECT_Q,
    "H (~30%)": ERROR_CORRECT_H,
}

MODULE_STYLES = {
    "사각형": SquareModuleDrawer,
    "둥근 사각형": RoundedModuleDrawer,
    "원형(점)": CircleModuleDrawer,
    "간격 있는 사각형": GappedSquareModuleDrawer,
    "세로 막대": VerticalBarsDrawer,
    "가로 막대": HorizontalBarsDrawer,
}

URL_RE = re.compile(r"^https?://", re.IGNORECASE)


def normalize_url(raw: str) -> str:
    text = raw.strip()
    if not text:
        return ""
    if not URL_RE.match(text):
        text = f"https://{text}"
    return text


def is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return bool(parsed.scheme in {"http", "https"} and parsed.netloc)
    except Exception:
        return False


def parse_urls(text: str) -> list[str]:
    seen: set[str] = set()
    urls: list[str] = []
    for line in text.splitlines():
        url = normalize_url(line)
        if not url or url in seen:
            continue
        seen.add(url)
        urls.append(url)
    return urls


def load_font(size: int) -> ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def overlay_center_text(
    img: Image.Image,
    text: str,
    *,
    text_color: str,
    badge_color: str,
    cover_ratio: float,
) -> Image.Image:
    """Draw short text on a badge in the QR center."""
    text = text.strip()
    if not text:
        return img

    image = img.copy()
    draw = ImageDraw.Draw(image)
    width, height = image.size
    max_w = int(width * cover_ratio)
    max_h = int(height * cover_ratio)

    font_size = max(12, int(min(max_w, max_h) * 0.45))
    font = load_font(font_size)
    padding = max(6, font_size // 4)

    while font_size > 10:
        bbox = draw.textbbox((0, 0), text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        if text_w + padding * 2 <= max_w and text_h + padding * 2 <= max_h:
            break
        font_size -= 2
        font = load_font(font_size)

    bbox = draw.textbbox((0, 0), text, font=font)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    box_w = text_w + padding * 2
    box_h = text_h + padding * 2
    left = (width - box_w) // 2
    top = (height - box_h) // 2
    right = left + box_w
    bottom = top + box_h
    radius = max(4, font_size // 3)

    draw.rounded_rectangle(
        (left, top, right, bottom),
        radius=radius,
        fill=ImageColor.getrgb(badge_color)[:3],
    )
    text_x = left + padding - bbox[0]
    text_y = top + padding - bbox[1]
    draw.text((text_x, text_y), text, font=font, fill=ImageColor.getrgb(text_color)[:3])
    return image


def make_qr(
    data: str,
    *,
    box_size: int,
    border: int,
    error_correction: int,
    fill_color: str,
    back_color: str,
    module_style: str,
    center_text: str = "",
    center_text_color: str = "#111111",
    center_badge_color: str = "#FFFFFF",
    center_cover_ratio: float = 0.28,
) -> Image.Image:
    qr = qrcode.QRCode(
        version=None,
        error_correction=error_correction,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)

    front = ImageColor.getrgb(fill_color)[:3]
    back = ImageColor.getrgb(back_color)[:3]
    drawer_cls = MODULE_STYLES.get(module_style, SquareModuleDrawer)

    img = qr.make_image(
        image_factory=StyledPilImage,
        module_drawer=drawer_cls(),
        color_mask=SolidFillColorMask(back_color=back, front_color=front),
    ).convert("RGB")

    if center_text.strip():
        img = overlay_center_text(
            img,
            center_text,
            text_color=center_text_color,
            badge_color=center_badge_color,
            cover_ratio=center_cover_ratio,
        )
    return img


def safe_filename(url: str, index: int) -> str:
    host = urlparse(url).netloc.replace(":", "_") or "qr"
    path = urlparse(url).path.strip("/").replace("/", "_")
    base = f"{index:03d}_{host}"
    if path:
        base = f"{base}_{path[:40]}"
    return re.sub(r"[^\w.\-]+", "_", base) + ".png"


def images_to_zip(items: list[tuple[str, Image.Image]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, img in items:
            img_buf = io.BytesIO()
            img.save(img_buf, format="PNG")
            zf.writestr(name, img_buf.getvalue())
    return buf.getvalue()


def image_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


st.set_page_config(
    page_title="Multi URL QR Maker",
    page_icon="▣",
    layout="wide",
)

st.title("Multi URL QR Maker")
st.caption("여러 URL을 한 번에 입력해 QR 코드를 생성하고 다운로드하세요.")

with st.sidebar:
    st.header("QR 옵션")
    module_style = st.selectbox(
        "모듈 모양",
        list(MODULE_STYLES.keys()),
        index=0,
        help="QR 전체는 정사각형을 유지하고, 내부 점(모듈) 모양만 변경합니다.",
    )
    box_size = st.slider("크기 (box size)", 4, 20, 10)
    border = st.slider("여백 (border)", 1, 8, 2)
    error_label = st.selectbox(
        "오류 복원 레벨",
        list(ERROR_LEVELS.keys()),
        index=3,
        help="가운데 글자를 넣을 때는 H(~30%)를 권장합니다.",
    )
    fill_color = st.color_picker("전경색", "#111111")
    back_color = st.color_picker("배경색", "#FFFFFF")

    st.subheader("가운데 글자")
    center_text = st.text_input(
        "표시할 단어",
        value="",
        max_chars=20,
        placeholder="예: SALE, 이벤트",
        help="짧게 입력하세요. 길수록 인식이 어려워질 수 있습니다.",
    )
    center_text_color = st.color_picker("글자색", "#111111")
    center_badge_color = st.color_picker("글자 배경색", "#FFFFFF")
    center_cover_ratio = st.slider(
        "가운데 영역 크기",
        min_value=0.15,
        max_value=0.40,
        value=0.28,
        step=0.01,
        help="QR 전체 대비 가운데 배지 최대 비율입니다.",
    )
    show_url = st.checkbox("QR 아래 URL 표시", value=True)

urls_text = st.text_area(
    "URL 목록 (한 줄에 하나)",
    height=220,
    placeholder="https://example.com\nhttps://github.com\nnaver.com",
    help="http/https가 없으면 자동으로 https://를 붙입니다. 중복 URL은 제거됩니다.",
)

col_gen, col_info = st.columns([1, 3])
with col_gen:
    generate = st.button("QR 생성", type="primary", use_container_width=True)

if generate:
    urls = parse_urls(urls_text)
    if not urls:
        st.warning("URL을 한 줄 이상 입력하세요.")
        st.stop()

    invalid = [u for u in urls if not is_valid_url(u)]
    valid = [u for u in urls if is_valid_url(u)]

    if invalid:
        st.error("유효하지 않은 URL이 있습니다:")
        for u in invalid:
            st.write(f"- `{u}`")
        if not valid:
            st.stop()

    level = ERROR_LEVELS[error_label]
    if center_text.strip() and level != ERROR_CORRECT_H:
        st.info("가운데 글자 사용 시 오류 복원 레벨을 H로 올리면 인식이 더 안정적입니다.")

    results: list[tuple[str, str, Image.Image]] = []

    progress = st.progress(0, text="QR 생성 중...")
    for i, url in enumerate(valid):
        img = make_qr(
            url,
            box_size=box_size,
            border=border,
            error_correction=level,
            fill_color=fill_color,
            back_color=back_color,
            module_style=module_style,
            center_text=center_text,
            center_text_color=center_text_color,
            center_badge_color=center_badge_color,
            center_cover_ratio=center_cover_ratio,
        )
        filename = safe_filename(url, i + 1)
        results.append((url, filename, img))
        progress.progress((i + 1) / len(valid), text=f"QR 생성 중... ({i + 1}/{len(valid)})")
    progress.empty()

    st.success(f"{len(results)}개의 QR 코드를 생성했습니다.")

    zip_items = [(name, img) for _, name, img in results]
    st.download_button(
        label="전체 ZIP 다운로드",
        data=images_to_zip(zip_items),
        file_name="qr_codes.zip",
        mime="application/zip",
        use_container_width=False,
    )

    cols_per_row = 3
    for row_start in range(0, len(results), cols_per_row):
        cols = st.columns(cols_per_row)
        for offset, (url, filename, img) in enumerate(results[row_start : row_start + cols_per_row]):
            with cols[offset]:
                st.image(img, use_container_width=True)
                if show_url:
                    st.caption(url)
                st.download_button(
                    label="PNG 다운로드",
                    data=image_to_png_bytes(img),
                    file_name=filename,
                    mime="image/png",
                    key=f"dl_{row_start + offset}",
                    use_container_width=True,
                )
else:
    st.info("왼쪽 옵션을 설정한 뒤 URL을 입력하고 **QR 생성**을 누르세요.")
