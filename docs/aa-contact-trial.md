# 単3端子の無通電ゲージ

本体や[電池蓋の試験片](aa-hatch-trial.md)には取り付けない。目的は底面の交換口と端子を挟む壁を分けて測ること。実電池・給電・配線は使わない。

## 印刷と確認

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の `prototype-cad` → `aa-contact-trial/`、または `mise run cad:aa-contact` の2点を各1個、出力姿勢のまま100%、壁3周、サポート・ブリムなし。端子に触れる試験は**カーボンや金属を含まないPETG**で行う。CF材に裸端子を挟まない。

- `aa-contact-frame.stl`：初層から0.20 mm。広い平面が底面の交換口。冷めたら四隅の脚を下にして平らな机に置く。
- `aa-contact-dummy.stl`：初層から0.25 mm、縦置き202層で長さ50.5 mm。両端が平らな最大外形用の樹脂円柱で、正極の突起や電池の肩は再現しない。

まず端子なしで、横にしたダミーを上から交換口へ通し、机に載せる。4脚で机までの高さを16.2 mmとし、直径14.5 mmなら交換口外面から軸まで8.95 mmになる。引っ掛かりと取り出しやすさを確認。上下が開いたゲージなので、持ち上げるときはダミーを支える。

## 端子候補の測定

[Keystone 209（板ばね）](https://www.keyelco.com/product-pdf.cfm?p=875) は切欠きのある端、[228（ボタン）](https://www.keyelco.com/product-pdf.cfm?p=877) は反対側。どちらも未採用。手持ち品は品番と実寸を先に確認し、異なる端子は無理にはめない。

1. 冷えた両端の壁厚、壁内寸、背面溝幅、ダミーの長さ・径を測る。端子の指定[取付壁厚](https://www.keyelco.com/category.cfm/Snap-On-Battery-Contacts/Snap-On-AA-Battery-Contacts/p/729/id/1219)は1.52～1.78 mm。測定できない場合や範囲外なら端子を挟まない。
2. 手元に対象品があり寸法を確認できた場合のみ、脚を上にして、接点を内向きに壁へ合わせる。抜け止めの返しがあるため、着脱を繰り返さない。浮き・横ずれ・割れ・白化・傾きがあれば中止。背面の耳の突出と引出し方向、脚を下にしても金属が机に触れないかも確認する。
3. 壁内面からボタンまでの突出を b、無荷重のばね突出を f として記録する。壁内寸 L からダミー長を引いた残りが装着時の両端子の突出合計 S、必要なばね変位は f＋b−S。変位が正でも許容変位・接触荷重が不明なうちはダミーを押し込まない。

[メーカー取付図 Fig. 1](https://beta.keyelco.com/userAssets/file/M65-batterymountingdetails.pdf#page=3) の L=54.1 mm は長さ50.3 mmに対する参考値。最大長50.5 mmの場合は S=3.6 mm。53×15.5 mmの交換口を軸方向にずらさず通るには、ボタンに当てた平端ダミーの中心ずれ |S/2−b| が1.25 mm以下、つまり b が0.55～3.05 mmの範囲にある必要がある。境界での余裕はゼロ。ばねを含む着脱経路・保持・絶縁を保証する条件ではない。

[試作寸法](../design/aa-contact-test.yaml)を用いた再生成は `python -m scripts.aa_contact_trial`。実寸と写真は [#52](https://github.com/yattn/keyboard/issues/52) に記録する。
