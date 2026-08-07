"""Multiple URL → QR code generator (Streamlit)."""

from __future__ import annotations

import io
import re
import zipfile
from urllib.parse import urlparse

import qrcode
import streamlit as st
from PIL import Image, ImageColor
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


def make_qr(
    data: str,
    *,
    box_size: int,
    border: int,
    error_correction: int,
    fill_color: str,
    back_color: str,
    module_style: str,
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
    )
    return img.convert("RGB")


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
    error_label = st.selectbox("오류 복원 레벨", list(ERROR_LEVELS.keys()), index=1)
    fill_color = st.color_picker("전경색", "#111111")
    back_color = st.color_picker("배경색", "#FFFFFF")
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
