# REQ-037 右側の機構試作

[要件PR #68](https://github.com/yattn/keyboard/pull/68) と [機構検討 #69](https://github.com/yattn/keyboard/issues/69) の標準右側を試す。現行の筐体・プレート・Pages・製造出力は置き換えない。実PCBデータは生成しない。

## 生成

既存のCADコンテナを使う。出力先には毎回、空または未作成のディレクトリを選ぶ。

```sh
podman build -t localhost/keyboard-dev:cad -f Containerfile.cad .
KEYBOARD_IMAGE=localhost/keyboard-dev:cad sh scripts/run-container.sh python -m scripts.c4_req037_trial --output generated/req037-study
```

嵌合試験片だけなら末尾に `--coupon-only` を追加する。STEPは比較・干渉確認用。STLは約80×37 mmの嵌合試験片2点だけを出力する。上部試験片は天面をベッドに向けてある。

## 構成と確認範囲

- 標準右側の外形・高さ18.4 mm、キーと光学位置を維持。上面と側壁を一体とし、電源スイッチ開口は内部を下に抜けるよう底面境界まで延長する。USB開口は維持。
- 底板に電池保持部と片側フック・反対側の解除ラッチを一体形成。電池蓋は独立。主球・電池・ケーブルを外し、底板を先に取り外す。公称の解除は爪を0.85 mm引き込み、2°開き、1 mmずらして下ろす。短い試験片の開き角は約3.5°。押し込み量や角度は量産公差ではない。
- 球受け・センサーと基板は、底板に付いたまま回転させない。底面側へまとめて抜いてから個別に外す案。別カセットは追加しない。球受けの位置決め・保持、基板側の局所逃げと実FPCは別途検証する。
- 生成時は有効なソリッド、着座、ラッチを規定変位させた複数姿勢と内部の下降姿勢を公称CADで確認。弾性変形、解除力、造形公差、耐久性、実配線や通電は未確認。

実物は試験片を先に評価する。過大な力、白化、割れがあれば押し込まない。右側全体の無通電仮組みは [#52](https://github.com/yattn/keyboard/issues/52) で扱う。
