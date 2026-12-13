# MX固定の試験片

`mise run cad:coupon` でMX角穴の試験片を生成する（Layout check の `prototype-cad` にも収録）。

| STL | 角穴 |
|---|---:|
| mx-14p00mm | 14.0mm |
| mx-14p20mm | 14.2mm |
| mx-14p40mm | 14.4mm |

厚さ1.5mm。[MX参考寸法](https://wiki.ai03.com/books/case-and-plate-design/page/switch-dimensions-and-physical-specifications)。初回の実物評価では14.0mmが最良だった。

本体と同じ印刷条件で平置きし、冷却後にスイッチを着脱して穴寸法・保持力・ガタを測る。選んだ穴径と板厚は [case.yaml](../design/case.yaml) の `prototype_plate` に反映する。
