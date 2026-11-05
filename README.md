# AviUtlIntervalPngExport

[最新版をダウンロード](https://github.com/GGAkyo/AviUtlIntervalPngExport/releases/latest)

指定したフレーム間隔でPNG画像を出力する、AviUtl 1.x / AviUtl2用の出力プラグインです。動画の確認用画像やスライド素材の取り出しに使えます。

## 対応版と導入

|環境|ファイル|配置先|
|---|---|---|
|AviUtl 1.x（32bit）|IntervalPngExport.auo / .ini|AviUtlのplugins直下|
|AviUtl2（64bit）|IntervalPngExport2.auo2 / .ini|アプリデータのPlugin、またはその専用子フォルダー|

AviUtlを終了してから、対応する版の2ファイルをコピーします。両版のファイルを取り違えないでください。AviUtl2の標準アプリデータは `C:\ProgramData\aviutl2` です。

## 使い方

1. 出力したいプロジェクトを開きます。
2. ファイル出力で「一定間隔PNG出力」を選びます。
3. 出力設定でフレーム間隔を指定し、保存先を選びます。
4. ファイル名の末尾へフレーム番号を付けたPNGが生成されます。

間隔は秒ではなくフレーム数です。例：30fpsで間隔30なら約1秒ごとです。PNGをPDF/PPTXへまとめる場合は [AviUtlExportSlides](https://github.com/GGAkyo/AviUtlExportSlides)を利用できます。

## ソースとビルド

`AviUtl1` / `AviUtl2` にVisual Studioプロジェクトを収録しています。C++デスクトップ開発環境を用意し、1.x用はWin32、2用はx64のRelease構成でビルドしてください。SDKは各版のものを使用します。

## ライセンス

自作コードはMITです。旧READMEの営利目的の再配布に関する制限は撤回し、MITに統一しました。AviUtl SDK・stb_image_writeはそれぞれの著作権表示・ライセンスを維持しています。

[作者のツール一覧](https://sonikiwa.netlify.app/tools.html)
