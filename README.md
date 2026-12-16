# timber

共有カレンダーサービス [TimeTree](https://timetreeapp.com/) から、指定した日付の予定を取得するコマンドラインツールです。予定を読み上げる音声ファイル (Google Home などで再生する用) も作成できます。

TimeTree Web 版が内部で利用している API を使っています。公式に公開された API ではないため、TimeTree 側の変更で動かなくなる可能性があります。

## 必要なもの

- [uv](https://docs.astral.sh/uv/)
  - Python 本体と依存パッケージ (`requests`, `python-dateutil`, `google-genai`) は `uv run` が自動でインストールします。使う Python のバージョンは `.python-version`、依存パッケージのバージョンは `uv.lock` で固定しています
- メールアドレスとパスワードでログインできる TimeTree アカウント
  - Apple / Google / Facebook アカウントでのログインには対応していません
- 読み上げ音声を作る場合は [Gemini API](https://ai.google.dev/gemini-api/docs/speech-generation) の API キー、または [Vertex AI](https://cloud.google.com/vertex-ai/generative-ai/docs/speech/gemini-tts) を有効にした Google Cloud プロジェクト

## セットアップ

```sh
git clone https://github.com/yteraoka/timber.git
cd timber
uv sync
```

`uv sync` を省略しても、初回の `uv run` で同じ準備 (`.venv` の作成と依存パッケージのインストール) が行われます。

## 使い方

ログイン情報を環境変数で渡します。

```sh
export TIMETREE_USERNAME=you@example.com
export TIMETREE_PASSWORD=your-password
```

[direnv](https://direnv.net/) を使う場合は `.envrc` に書いておくと便利です (`.envrc` は `.gitignore` 済み)。

```sh
# 今日の予定
uv run timetree

# 指定日の予定
uv run timetree 2026-10-01

# カレンダーを指定し、キープを除外して JSON で出力
uv run timetree 2026-10-01 -c 家族の予定 --exclude-keep --json
```

リポジトリの外からも `timetree` コマンドとして使いたい場合は、uv のツールとしてインストールします。

```sh
uv tool install .
timetree 2026-10-01
```

### オプション

| オプション | 説明 |
| --- | --- |
| `date` | 取得する日付 (`YYYY-MM-DD`)。省略時は今日 |
| `-c`, `--calendar` | 対象カレンダー。名前・alias_code (URL の `/calendars/xxxx` 部分)・ID のいずれかで指定。複数指定可。省略時は全カレンダー |
| `--tz` | 日付の解釈と表示に使うタイムゾーン (既定: `Asia/Tokyo`) |
| `--exclude-keep` | キープ (`category` が 2 の予定) を除外する |
| `--session-file` | ログインセッションの保存先 (既定: `$XDG_CACHE_HOME/timetree/session.json`、未設定なら `~/.cache/timetree/session.json`) |
| `--json` | JSON で出力する |

### 出力例

テキスト出力では、終日予定を先頭に、その後に開始時刻順で 1 行ずつ表示します (タブ区切り)。

```
終日	燃えるゴミ	[家族の予定]
終日 2026-09-30 - 2026-10-02	出張	[家族の予定]
10:00 - 11:00	歯医者	[家族の予定]	@駅前歯科
```

`--json` を付けると次の形式で出力します。

```json
[
  {
    "calendar": "家族の予定",
    "title": "歯医者",
    "all_day": false,
    "start": "2026-10-01T10:00:00+09:00",
    "end": "2026-10-01T11:00:00+09:00",
    "location": "駅前歯科",
    "note": "",
    "url": "",
    "category": 1,
    "label": "ママ"
  }
]
```

終日予定の `start` / `end` は日付 (`YYYY-MM-DD`) で、`end` はその日を含む最終日です。`label` は予定に付けたラベルの名前で、名前の無いラベルの場合は空文字になります。

## 予定の読み上げ音声を作る

`timetree-tts` は指定日の予定を読み上げ用の文章にし、Gemini API の TTS モデルで音声ファイルにします。TimeTree のログイン情報に加えて、Gemini API のキーを環境変数で渡します (`GOOGLE_API_KEY` でも可)。

```sh
export GEMINI_API_KEY=your-api-key

# 今日の予定を schedule.wav に出力
uv run timetree-tts

# Flash-Lite モデルで MP3 に出力
uv run timetree-tts --model flash-lite -o today.mp3

# 音声を作らず、読み上げる文章だけ確認する
uv run timetree-tts --text-only
```

読み上げる文章は次のようになります。

```
タイムツリーです。10月9日、金曜日。今日の予定は3件です。
終日、家族、燃えるゴミ。
10月8日から10月10日まで、パパ、出張。
10時から11時30分まで、ママ、歯医者、場所は駅前歯科。
以上です。
```

予定にラベルが付いていれば、そのラベル名 (「パパ」「ママ」など) を誰の予定かとしてタイトルの前に読み上げます。名前の無いラベルの予定はタイトルだけを読みます。

### Gemini API キーの作成

1. [Google AI Studio の API キーのページ](https://aistudio.google.com/apikey) を開き、Google アカウントでログインします (初回は利用規約への同意を求められます)
2. 「API キーを作成」(Create API key) を押します
3. キーを紐付ける Google Cloud プロジェクトを選びます。プロジェクトが無ければ、その場で新しく作成できます
4. 表示された API キーをコピーし、`GEMINI_API_KEY` に設定します

`TIMETREE_USERNAME` などと同じく、`.envrc` に書いておくと便利です。API キーはパスワードと同じように扱い、リポジトリにコミットしないでください。

API キーは無料枠で使い始められますが、無料枠にはリクエスト数の制限があり、送信した内容が Google のサービス改善に使われることがあります。制限を超えて使う場合や、データを改善に使わせたくない場合は、AI Studio でプロジェクトに課金 (Billing) を設定してください。料金と制限は [料金ページ](https://ai.google.dev/gemini-api/docs/pricing) と [レート制限のページ](https://ai.google.dev/gemini-api/docs/rate-limits) で確認できます。

### Vertex AI で使う

Gemini API キーの代わりに、Google Cloud の Vertex AI 経由でも音声を作れます。Gemini API の前払いクレジットを使い切ったときや、Google Cloud の請求先アカウントにまとめて後払いで請求したいときに使います。

1. Google Cloud プロジェクトで Vertex AI API を有効にし、Application Default Credentials (ADC) でログインします

   ```sh
   gcloud services enable aiplatform.googleapis.com --project your-project-id
   gcloud auth application-default login
   ```

2. 環境変数で Vertex AI を使うよう指定して実行します。`GEMINI_API_KEY` / `GOOGLE_API_KEY` が設定されていると Gemini API 側に接続するため、外しておきます

   ```sh
   unset GEMINI_API_KEY GOOGLE_API_KEY
   export GOOGLE_GENAI_USE_VERTEXAI=true
   export GOOGLE_CLOUD_PROJECT=your-project-id
   export GOOGLE_CLOUD_LOCATION=global

   uv run timetree-tts
   ```

#### Gemini API が使えないときだけ Vertex AI を使う

`GEMINI_API_KEY` (または `GOOGLE_API_KEY`) と `GOOGLE_CLOUD_PROJECT` の両方を設定し、`GOOGLE_GENAI_USE_VERTEXAI` は設定せずに実行します。まず Gemini API で音声を作り、次のエラーが返ったときだけ Vertex AI で作り直します。無料枠で足りる日は Gemini API の無料枠を使い、使い切った日だけ Vertex AI の料金がかかります。

- 402: 前払いクレジットを使い切った
- 429: 無料枠などのリクエスト数の制限を超えた

```sh
export GEMINI_API_KEY=your-api-key
export GOOGLE_CLOUD_PROJECT=your-project-id
export GOOGLE_CLOUD_LOCATION=global   # 省略すると global

uv run timetree-tts
```

Vertex AI に切り替えると、`warning: Gemini API failed (402), falling back to Vertex AI` のように標準エラーに表示します。Vertex AI の認証には API キーではなく ADC を使うので、上の手順で ADC を設定しておいてください。`GOOGLE_CLOUD_PROJECT` を設定していなければ切り替えず、エラーで終了します。

Vertex AI で使うときは、次の点が Gemini API と異なります。

- 出力は WAV (`.wav`) だけです。`.mp3` を指定するとエラーになります。Vertex AI に切り替える場合も同じなので、切り替えを使うときは `.wav` で出力してください
- TTS モデルが Vertex AI の Interactions API に対応していないため、`generate_content` API で音声を作ります。`--style` の話し方の指示は、本文と見出しで分けて TTS モデルに渡します
- 料金はプロジェクトの請求先アカウントに請求されます。[Vertex AI の料金ページ](https://cloud.google.com/vertex-ai/generative-ai/pricing) で確認し、必要なら予算アラートを設定してください

#### 料金の目安

Gemini API の有料ティアの単価は次のとおりです (2026 年 12 月時点、[Gemini API の料金ページ](https://ai.google.dev/gemini-api/docs/pricing) より、100 万トークンあたり)。2026 年 12 月 31 日までの単価で、2027 年 1 月 1 日からは 2 倍になります。

| モデル | 入力 (テキスト) | 出力 (音声) | 2027 年 1 月 1 日から |
| --- | --- | --- | --- |
| `gemini-3.8-flash-tts` (`flash`) | $0.50 | $9.00 | 入力 $1.00 / 出力 $18.00 |
| `gemini-3.8-flash-lite-tts` (`flash-lite`) | $0.50 | $6.00 | 入力 $1.00 / 出力 $12.00 |

- 音声は 1 秒あたり 25 トークンとして数えます。10 秒の音声で、`flash` は約 $0.00225、`flash-lite` は約 $0.0015 です
- Vertex AI の単価は、公式の [Vertex AI の料金ページ](https://cloud.google.com/vertex-ai/generative-ai/pricing) で確認できませんでした (Cloud Billing の SKU 一覧にも、これらの TTS モデルの SKU はまだありません)。料金比較サイトでは Gemini API と同じ単価とされています。実際の請求額は Google Cloud コンソールの「お支払い」で確認してください

予定 2 件 (約 18 秒の音声) を Vertex AI で作ったときは、入力が 92 トークン、出力が 439〜471 トークンでした。1 回あたりの料金は次のとおりです。

| モデル | 1 回あたり | 毎日 1 回、30 日 | 2027 年 1 月 1 日から (30 日) |
| --- | --- | --- | --- |
| `flash` | 約 $0.0043 | 約 $0.13 | 約 $0.26 |
| `flash-lite` | 約 $0.0027 | 約 $0.08 | 約 $0.16 |

予定が多いほど音声が長くなり、料金も増えます。

#### 最小権限のサービスアカウントで使う

自分の Google アカウントの ADC で実行すると、そのアカウントの強い権限で API を呼ぶことになります。定期実行するサーバーなどでは、音声の生成だけができるサービスアカウントを作って使うと安全です。

事前定義ロールの Vertex AI ユーザー (`roles/aiplatform.user`) には、モデルの呼び出し以外の権限も数百含まれています。`timetree-tts` に必要なのはモデルの呼び出し (`generateContent`) に使う `aiplatform.endpoints.predict` だけなので、この権限だけを持つカスタムロールを作って付与します。

```sh
PROJECT_ID=your-project-id
SA_NAME=timetree-tts
SA_EMAIL=${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com

# 1. モデルの呼び出しだけを許可するカスタムロール
gcloud iam roles create vertexAiPredictOnly --project "$PROJECT_ID" \
  --title "Vertex AI Predict Only" \
  --description "Call Vertex AI models (generateContent) only" \
  --permissions aiplatform.endpoints.predict \
  --stage GA

# 2. サービスアカウント
gcloud iam service-accounts create "$SA_NAME" --project "$PROJECT_ID" \
  --display-name "timetree-tts"

# 3. サービスアカウントにカスタムロールを付与
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member "serviceAccount:${SA_EMAIL}" \
  --role "projects/${PROJECT_ID}/roles/vertexAiPredictOnly" \
  --condition None
```

サービスアカウントの認証情報は、実行する環境に合わせて次のどちらかで渡します。

- **自分のアカウントからサービスアカウントの権限を借りる (推奨)**: 鍵ファイルを作らずに済みます。IAM Service Account Credentials API を有効にし、自分のアカウントにサービスアカウント トークン作成者 (`roles/iam.serviceAccountTokenCreator`) のロールを、そのサービスアカウントに対して付与してから ADC を作り直します。付与した権限が反映されるまで 1〜2 分かかり、その間は `iam.serviceAccounts.getAccessToken` の権限エラーになります

  ```sh
  gcloud services enable iamcredentials.googleapis.com --project "$PROJECT_ID"
  gcloud iam service-accounts add-iam-policy-binding "$SA_EMAIL" --project "$PROJECT_ID" \
    --member "user:you@example.com" \
    --role roles/iam.serviceAccountTokenCreator
  gcloud auth application-default login --impersonate-service-account "$SA_EMAIL"
  ```

- **鍵ファイルを使う**: gcloud にログインしていないマシン (自宅のサーバーなど) で実行する場合です。作成した JSON 鍵のパスを `GOOGLE_APPLICATION_CREDENTIALS` に設定します。鍵ファイルはパスワードと同じように扱い、リポジトリにコミットしないでください。組織のポリシーで鍵の作成が禁止されている場合は作れません

  ```sh
  gcloud iam service-accounts keys create ~/.config/timetree/sa-key.json \
    --iam-account "$SA_EMAIL"
  chmod 600 ~/.config/timetree/sa-key.json
  export GOOGLE_APPLICATION_CREDENTIALS=~/.config/timetree/sa-key.json
  ```

どちらの場合も、`GOOGLE_GENAI_USE_VERTEXAI` などの環境変数は上と同じように設定します。Cloud Run や Compute Engine で実行する場合は、鍵ファイルを使わず、このサービスアカウントを実行環境に割り当ててください。

### オプション

`date`, `-c`, `--tz`, `--exclude-keep`, `--session-file` は `timetree` と同じです。

| オプション | 説明 |
| --- | --- |
| `-o`, `--output` | 出力ファイル (既定: `schedule.wav`)。拡張子で形式を決めます (`.wav`: 24kHz モノラル 16bit PCM の WAV、`.mp3`: MP3)。Vertex AI では `.wav` のみ |
| `-m`, `--model` | TTS モデル。`flash` (`gemini-3.8-flash-tts`、既定)、`flash-lite` (`gemini-3.8-flash-lite-tts`)、またはモデル ID をそのまま指定 |
| `--voice` | 声の名前 (既定: `Kore`)。`Puck`, `Charon`, `Aoede` など。一覧は [ドキュメント](https://ai.google.dev/gemini-api/docs/speech-generation) を参照 |
| `--style` | 話し方の指示 (既定: 朝のお知らせのように明るく落ち着いたトーン)。空文字を渡すと指定しません |
| `--yomi-file` | 読み方の辞書 (既定: `$XDG_CONFIG_HOME/timetree/yomi.toml`、未設定なら `~/.config/timetree/yomi.toml`)。既定の場所に無ければ辞書なしで動きます |
| `--text-only` | 音声を作らず、読み上げる文章を表示して終了します |

### 読み方の辞書

TTS モデルが予定のラベル名・タイトル・場所の読み方を間違える場合は、読み方の辞書に登録しておくと、その語を読みに置き換えてから音声にします。辞書は `語 = "読み"` の形式の TOML ファイルです。

```toml
"上野" = "うえの"
"上野駅" = "うえのえき"
"駅前歯科" = "えきまえしか"
"PTA" = "ピーティーエー"
```

- 置き換えるのは予定のタイトルと場所だけです
- 長い語を優先して置き換えます (上の例の「上野駅」は「上野」より先に一致します)。置き換えた後の文字列が再度置き換えられることはありません
- ひらがなにすると抑揚が不自然になる場合は、`"上野" = "上の"` のように漢字を混ぜた読みも使えます
- `--text-only` で置き換え後の文章を確認できます

## 仕組み

1. `https://timetreeapp.com/signin` の `<meta name="csrf-token">` から CSRF トークンを取得し、`PUT /api/v1/auth/email/signin` でログインします
2. `GET /api/v2/calendars` でカレンダー一覧を取得します
3. `GET /api/v1/calendar/{id}/events/sync` で予定を取得します。日付範囲を指定する API が無いため、`chunk` が `true` の間 `since` を付けて取得を繰り返し、全件を取得してから指定日の予定を絞り込みます
4. 繰り返し予定は `RRULE` を展開して判定します

### ログインセッションの再利用

ログイン API には回数制限があり、短時間に何度もログインすると `HTTP 429` で失敗します。これを避けるため、ログイン後のセッション (Cookie と CSRF トークン) を `--session-file` のパスにパーミッション 600 で保存し、次回以降の実行で再利用します。保存したセッションが無効になっている場合だけ自動でログインし直します。

`HTTP 429` が出た場合は、しばらく時間を置いてから再実行してください。

## 開発

テストは pytest で、TimeTree や Gemini API には接続せずに実行します。

```sh
uv run pytest
```

Pull Request では GitHub Actions (`.github/workflows/ci.yml`) でテストと、ワークフローのロックファイル (`.github/workflows/actions.lock`) の検証を実行します。ワークフローを追加したり `uses:` を変更したりしたときは、[gh-actions-lock](https://github.com/github/gh-actions-lock) でロックファイルを更新してコミットしてください。

```sh
gh extension install github/gh-actions-lock
gh actions-lock
```

依存パッケージと GitHub Actions は Renovate で更新します。major 以外の更新は、CI が全て成功すると GitHub の auto-merge で自動的にマージされます。

## 注意事項

- キープを `category` が 2 の予定として扱っていますが、TimeTree の仕様として確認したものではありません
- 予定を毎回全件取得するため、予定の多いカレンダーでは実行に数秒かかります
