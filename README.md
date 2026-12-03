# Kotoba Trip(仮)— 紹介ページ

ヨーロッパ(フランス語・ドイツ語・イタリア語・スペイン語)の人向けに、
「日本旅行の前に、自分の言葉で AI と日本語を話す練習ができる」サービスを紹介し、順番待ちの登録を集めるページです。
アプリはまだありません。登録の数で需要を確かめてから作ります。

## 公開までの準備(オーナー)

1. **Tally** でフォームを作る(https://tally.so)
   - 項目: メールアドレス(必須)、旅行の予定時期(任意)、同意のチェック(必須:「Kotoba Trip の開始のお知らせを受け取ることに同意します」)
   - 隠しフィールド `lang` を追加する(ページの言語が自動で入る)
   - 公開して、フォームのURL(`https://tally.so/r/...`)をコピーする
2. `site/config.json` に入れる
   - `tally_form_url`: フォームのURL
   - `contact_email`: 削除の依頼などを受けるメールアドレス(公開されるので、専用のものがおすすめ)
   - `operator`: 運営者の名前(個人名または屋号。ドイツなどでは表示が必要)
3. `python build.py` で `docs/` を作り、PR を出す。マージしたら GitHub Pages を `main` の `/docs` で有効にする

## 開発

- 文章: `site/i18n/{fr,de,it,es}.json`(4言語とも同じ形にする)、日本語の例文: `site/phrases.json`
- 見た目: `site/template.html`
- 下見: `python build.py --preview` → `preview/fr/index.html` をブラウザで開く
- テスト: `python -m unittest`(標準ライブラリだけ)

## このページがしないこと

- 外部のフォント、解析ツール、Cookie を使わない。訪問者の情報は、フォームを開くまでどこにも送られない
- 登録者の情報はこのリポジトリに入れない(Tally に保存される)

## 会話アプリ(`app/` と `kotoba/`)

場面(レストラン・駅・旅館・お店)を選んで、AI の店員さんと日本語で話す練習をします。

- AI は日本語で答え、ローマ字と訳をつけ、声で読み上げる
- 自分の発言には「通じる/ここを直すと自然」の一言をつける
- 次に言えることを3つ出す。タップすると入力欄に入り、音声も流れる
- マイクで話せる(ブラウザの音声認識。Chrome・Safari)
- 画面の言葉: フランス語・ドイツ語・イタリア語・スペイン語

動かし方:

```
python -m kotoba --demo   # AI なしの決まった会話で画面を試す(APIキー不要)

pip install -r requirements.txt
cp .env.example .env      # ANTHROPIC_API_KEY を入れる
python -m kotoba          # http://127.0.0.1:8000/
```

AI は Claude Sonnet 5.5(effort low)。`KOTOBA_MODEL=claude-haiku-5-5` にすると、約20分の1の料金になります。
1分あたり15回・1日2000回までに制限しています(`.env` で変更可)。
