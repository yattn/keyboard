# サターン風十字キーの筐体統合案（REQ-038 / HW-003）

左の操作円盤をPALM側へ寄せ、BMP Boostを左右とも電池側へ配置した、C4の無通電候補。43個のMXを維持する。[設計エディター](https://yattn.github.io/keyboard/)の登録案であり、本体印刷や実PCBの発注には使わない。

## CADとエディター

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の通常実行で、`c4-integration-cad` に組立STEPと検証レポート、`c4-editors` に2D・3D・登録CADがある。登録CADの円盤・十字型操作面・押圧部は組立座標にあり、印刷には `prototype-cad` → `dpad-trial/` の造形姿勢のファイルを使う。登録CADを見る場合はエディターのフォルダーを `python3 -m http.server --bind 127.0.0.1` で配信し、http://localhost:8000 を開く。ローカル生成は既存のCAD環境で `mise run cad:c4-dpad`。編集する場合は出力の `keyboard-shape.json` をエディターで開き、保存した共通JSONを、CAD環境で `python -m scripts.c4_integration --dpad --input … --output …` に渡す。

## 構造と評価

- 円盤・別体の十字型操作面・押圧部は[単体試験](dpad-trial.md)と同じ機構。操作面は2本の角軸で圧入する。直径38 mmの円盤は、厚さ3.2 mmの本体に角穴用の層を重ね、操作面までの突出は9.6 mm。上面の丸穴で球面支点を受け、下面の案内で押圧部の回り過ぎを抑える。
- 円盤の中心は (46.5, 85.5) mm。傾動時の上面の占有径は40 mm。標準C4の位置では親指キーまで18 mmしかないため、標準の配置見本は直径29.6 mmのまま。
- 共通JSONの占有径32.6 mmは、天板下の伝達部と位置確認板の逃げに使う。底側にラバー座を置く。ラバーの中央に穴を開けず、取り外せるようにする。実接点基板の代わりに無通電の支持面を使う。MXと同じ基板面に接点を置くための高さ合わせは [#110](https://github.com/yattn/keyboard/issues/110) で扱う。
- 登録CADの電池蓋はピン式。[差し込み式の電池蓋](aa-hatch-trial.md)と[共通基板面の十字キー](dpad-trial.md)は単体で評価し、登録CADとは組み合わせない。
- CADの傾動確認は芯ずれ0.15 mm・回転±1°までの標本。4°ねじったまま真っすぐ7°傾けた負例で、案内と干渉した。組立時は押圧部の向きを合わせ、引っ掛かった場合は力を加えない。角穴の実保持・ラバーの実ストロークと復帰は現物で確認する。
- 評価は[機構試験 #52](https://github.com/yattn/keyboard/issues/52)に従う。まず単体で着脱と保持、標準パッドとの大きさ・高さ比較、ラバーの無加工装着、上下左右・斜め・相反位置の押し込み・復帰を確かめる。本体はB2と右側の評価が済んでから。実接点の設計・通電は別工程。
