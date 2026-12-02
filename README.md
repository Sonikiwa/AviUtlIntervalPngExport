# AviUtlIntervalPngExport

[最新版をダウンロード](https://github.com/Sonikiwa/AviUtlIntervalPngExport/releases/latest)

AviUtlの出力補助ツール集です。一定間隔のPNG出力に加え、AviUtl 1.xのシーンを**編集可能なPowerPoint（PPTX）**へ変換するツールを収録しています。

## PNG出力の対応版と導入

|環境|ファイル|配置先|
|---|---|---|
|AviUtl 1.x（32bit）|IntervalPngExport.auo / .ini|AviUtlのplugins直下|
|AviUtl2（64bit）|IntervalPngExport2.auo2 / .ini|アプリデータのPlugin、またはその専用子フォルダー|

AviUtlを終了してから、対応する版の2ファイルをコピーします。両版のファイルを取り違えないでください。AviUtl2の標準アプリデータは `C:\ProgramData\aviutl2` です。

## PNG出力の使い方

1. 出力したいプロジェクトを開きます。
2. ファイル出力で「一定間隔PNG出力」を選びます。
3. 出力設定でフレーム間隔を指定し、保存先を選びます。
4. ファイル名の末尾へフレーム番号を付けたPNGが生成されます。

間隔は秒ではなくフレーム数です。例：30fpsで間隔30なら約1秒ごとです。

## 編集可能なPPTXに変換する（AviUtl 1.x）

[EditablePptxExport.zipをダウンロード](https://github.com/Sonikiwa/AviUtlIntervalPngExport/releases/latest/download/EditablePptxExport.zip)

画像をスライドに貼り付けるだけの変換ではありません。文字はテキストボックス、静止画像は個別の画像、対応する背景・図形はPowerPointの図形として作ります。生成後に文字のコピー・検索・編集ができます。

1. ZIPを展開し、Python 3.10以上（tkinterを含む）を用意して `setup.cmd` を実行します。
2. `launch.cmd` で画面を開き、拡張編集から保存したEXOを選択します。
3. 保存先とフレーム間隔を指定して変換します。元画像ファイルも必要です。
4. AviUtl内から直接起動する場合は、任意で `plugin/build.cmd` から `EditablePptxExport.auf` をビルドして導入できます。今回のZIPには起動用DLLは含みません。詳細READMEを参照してください。

編集可能PPTXは**AviUtl 1.10＋拡張編集0.92用の試作機能**です。AviUtl2には対応していません。未対応の効果や設定はレポートへ記録し、既定では変換を停止します。詳細・対応範囲は [編集可能PPTXのREADME](EditablePptxExport/README.md) を参照してください。

旧AviUtlExportSlides（PNGを画像としてPPTXに貼り付ける補助ツール）は不要になったため、独立した案内・配布を終了しました。PNG出力機能は従来どおり残しています。

## ソースとビルド

`AviUtl1` / `AviUtl2` にVisual Studioプロジェクトを収録しています。C++デスクトップ開発環境を用意し、1.x用はWin32、2用はx64のRelease構成でビルドしてください。SDKは各版のものを使用します。

## ライセンス

自作コードはMITです。旧READMEの営利目的の再配布に関する制限は撤回し、MITに統一しました。AviUtl SDK・stb_image_writeはそれぞれの著作権表示・ライセンスを維持しています。

[作者のツール一覧](https://sonikiwa.netlify.app/tools.html)
