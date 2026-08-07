# Multi URL QR Maker

여러 URL을 한 번에 QR 코드로 생성하는 Streamlit 웹앱입니다.

## 실행

```bash
pip install -r requirements.txt
streamlit run app.py
```

## 기능

- 여러 URL을 한 줄에 하나씩 입력해 일괄 QR 생성
- `http`/`https` 없으면 `https://` 자동 추가
- 크기, 여백, 오류 복원 레벨, 색상 설정
- 개별 PNG / 전체 ZIP 다운로드
