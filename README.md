# Bookoff Scanner

スマホカメラで商品撮影 → Gemini Vision で商品認識 → eBay相場取得 → 利益計算を10秒以内に完了するブックオフ店内リサーチPWA。

---

## セットアップ手順

### 1. 依存パッケージのインストール

```bash
cd bookoff-scanner
pip install -r requirements.txt
```

### 2. `.env` ファイルの設定

```env
EBAY_CLIENT_ID=your_ebay_client_id
EBAY_CLIENT_SECRET=your_ebay_client_secret
GEMINI_API_KEY=your_gemini_api_key
```

Gemini APIキーは [Google AI Studio](https://aistudio.google.com/) で取得できます。

---

## 起動コマンド

```bash
uvicorn backend.main:app --reload --port 8000
```

ブラウザで `http://localhost:8000` にアクセスして動作確認できます。

---

## スマホからのアクセス方法

1. PCとスマホを **同じWiFiネットワーク** に接続する
2. PCのIPアドレスを確認:
   - Mac: `ipconfig getifaddr en0`
   - Windows: `ipconfig` → IPv4アドレス
3. スマホのブラウザで `http://<PCのIPアドレス>:8000` を開く
4. サーバーをLAN公開する場合は以下で起動:

```bash
uvicorn backend.main:app --reload --port 8000 --host 0.0.0.0
```

> **PWAとしてホーム画面に追加:** iOSはSafariの「共有→ホーム画面に追加」、Androidは「メニュー→アプリをインストール」

---

## iOS Safariでカメラが動かない場合

iOS Safariでは `getUserMedia` に制限があります。アプリはファイルピッカー（`input[type=file capture=environment]`）を主要手段として使用しているため、通常は問題ありません。

動かない場合の対処:
- Safari 14.5以降を使用しているか確認
- `設定 > Safari > カメラ` が「許可」になっているか確認
- HTTPSまたはlocalhostで接続しているか確認（`http://` では getUserMedia が動作しない場合あり）
- ギャラリーボタン（🖼）から画像を選択する方法でも動作します

---

## トラブルシューティング

### eBay API 401エラー
- `.env` の `EBAY_CLIENT_ID` / `EBAY_CLIENT_SECRET` が正しいか確認
- eBay Developer Portal でアプリが **Production** 環境で有効化されているか確認
- トークンキャッシュをリセットするにはサーバーを再起動

### Gemini API エラー
- `GEMINI_API_KEY` が正しいか確認
- [Google AI Studio](https://aistudio.google.com/) でキーが有効か確認
- 画像サイズが大きすぎる場合は自動的にJPEG圧縮されます

### Marketplace Insights API 403
- eBay Marketplace Insights API は追加申請が必要な場合があります
- アプリは自動的に Browse API にフォールバックします（問題なし）

### 落札実績が0件と表示される
- 英語クエリを修正して再検索してください
- 商品名を短くシンプルにすると結果が増えます（例: "Nintendo DS" のみ）

### CORS エラー
- フロントエンドは FastAPI から直接配信されるため、通常CORSは問題になりません
- 別ポートで開発する場合は `backend/main.py` の `allow_origins` を調整してください

---

## Render.com へのデプロイ手順

### 1. GitHubリポジトリを接続

1. [render.com](https://render.com) にログイン（GitHubアカウントで登録可）
2. ダッシュボードで **New → Web Service** をクリック
3. **Connect a repository** で `bookoff-scanner` リポジトリを選択
4. Render が `render.yaml` を自動検出し、設定が自動入力される

### 2. 環境変数の設定

デプロイ画面の **Environment Variables** セクションで以下を入力：

| Key | Value |
|-----|-------|
| `EBAY_CLIENT_ID` | eBay Developer Portal の App ID |
| `EBAY_CLIENT_SECRET` | eBay Developer Portal の Cert ID |
| `GEMINI_API_KEY` | Google AI Studio で取得したAPIキー |

> 環境変数は後から **Dashboard → Service → Environment** でも変更できます。

### 3. デプロイ実行

**Create Web Service** ボタンをクリック。初回ビルドに2〜3分かかります。

### 4. スマホからアクセス

デプロイ完了後、以下のようなURLが発行されます：

```
https://bookoff-scanner.onrender.com
```

スマホのSafari / ChromeでこのURLを開くだけで利用できます。
PWAとしてホーム画面に追加すると、アプリのように使えます。

> **注意:** Render の無料プランはアクセスがない状態が続くとスリープします。
> 初回アクセスに30秒ほどかかる場合があります。

---

## ファイル構成

```
bookoff-scanner/
├── backend/
│   ├── main.py         # FastAPI エントリポイント・静的ファイル配信
│   ├── ebay.py         # eBay Browse API / Marketplace Insights クライアント
│   ├── gemini.py       # Gemini Vision クライアント
│   └── cache.py        # OAuth トークン・為替レートのインメモリキャッシュ
├── frontend/
│   ├── index.html      # PWA シングルページアプリ（全UI）
│   ├── manifest.json   # PWA マニフェスト
│   └── sw.js           # Service Worker（オフライン対応）
├── .env                # APIキー（gitignore推奨）
├── requirements.txt
└── README.md
```
