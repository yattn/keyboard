# 筐体の設計と印刷

[標準JSON](../design/keyboard-shape.json) と [case.yaml](../design/case.yaml)、[electronics.yaml](../design/electronics.yaml) を寸法の正本とする。現在の出力は無通電の機構試作用。M2ネジを使う現行試作は [SPEC.md](../SPEC.md) の REQ-027 に未適合のため、最終筐体の組立構造には使用しない。

## 印刷と組立

[Layout check](https://github.com/yattn/keyboard/actions/workflows/check.yml) の成果物 `c4-integration-cad` を使う。右側から試す。

| STL | 印刷・組立 |
|---|---|
| c4-right-bottom | 外底面を下にする |
| c4-right-plate | 平らな面をベッドに置く |
| c4-right-lid | 平置き。テープで引き手と仮保持 |
| c4-right-fit-board | 平置き。プレート下面から3.5mmの仮スペーサーとテープで位置決め |

ファイル名に `-ref-` を含むものは部品包絡で印刷不要。USB開口のブリッジとセンサー支持部をスライスで確認する。M2×5〜6mmを仮締結に使い、下穴に合わないネジは無理にねじ込まない。位置確認板にコンスルーを圧入しない。スイッチはテープで仮固定する。

**実電池・USB給電なしで組み立てる。** 単3形状は不活性ダミーと底面の0.5mm非導電性スペーサーで確認する。端子と絶縁が確定するまで実電池は使わない。CF入り樹脂と露出導体を接触させない。

## 外形

左右のキーと球、電池蓋・BMPの個別包絡から外周を生成し、共通壁厚を加える。手前の斜辺はキー・球・PALMに沿わせる。PCB包絡はキーとBMPを収容する領域から電池通過部・球・センサー保持部・締結柱を除く。

上面視のYは手前、角度は時計回り。JSONの `electronics` は右側の電池中心とBMPのUSB端面中心を指定し、左は鏡映する。

## 高さの根拠

球露出25mmを維持した場合の現行包絡による高さ下限（mm）。

| 制約 | 下限 |
|---|---:|
| センサー保持部（上下0.5mm離隔） | 18.187 |
| 電池＋絶縁材用空間＋底板＋プレート | 17.7 |
| USB挿入包絡と底板の非接触 | 17.5超 |

試作高さ18.4mmでは保持部の下面余裕0.713mm、上面余裕0.526mm、USB下面余裕0.9mm。球・センサーの支持寸法は [球支持部](orbit40-support.md) を参照。

## 部品包絡の根拠

- [AA/LR6寸法図](https://www.microbattery.com/pub/media/tech-specs/energizer/energizer-alkaline-battery-003-2014.pdf): 最大長50.5mm、直径14.5mm。底面に絶縁材用0.5mm、上方通過53×15.5mm、蓋開口57×17mmを確保。セル長手方向の1/4・3/4位置の側方リブで転がりを抑える。
- [BMP Boost](https://github.com/sekigon-gonnoc/BLE-Micro-Pro/tree/c53c3bf3d0a6a6233e8bbdc19ed481fbb3e6dec0/bmp-boost): 下面実装、2.5mmコンスルー。PCB上面はプレート上面から5mm、基板厚1.6mmを試作値とする。USB挿入包絡13×35×8mm。参考寸法: [Kailhソケット](https://mkbd.ru/datasheets/Kailh/Kailh_hotswap-socket_MX-CPG151101S11.pdf)、[KiSwitchフットプリント](https://github.com/kiswitch/kiswitch/blob/aefcf65038d48d2666ff14530d482be3c350fa6e/library/footprints/Switch_Keyboard_Hotswap_Kailh.pretty/SW_Hotswap_Kailh_MX_1.00u.kicad_mod)。
- M2締結柱の径はネジ頭径と貫通穴＋両側の最小肉厚の大きい方（現行4.8mm）。蓋は段付き座で支持する。
- [K3-1280S-F1](https://img.iceasy.com/product/product/files/202108/123CC646CF72A23B462032535BCF4159.pdf): 本体9.1×3.5×3.5mm（±0.2）、突出・移動量各2±0.2mm。仮包絡9.5×3.9×3.7mm、操作開口7×4.5mm。
- [GT-F0501SR10-06S1101](https://www.dg-switch.com/uploads/soft/231226/GT-F0501SR10-XXXXX01.pdf): 6P・0.5mmピッチ、幅4.77mm、高さ1mm。開閉包絡5.2×3.8×3mmと直線入口4.1×4mmを確保する。ケーブル全経路ではない。

CAD寸法は試作値。物理的な評価項目と結果は [Issue #52](https://github.com/yattn/keyboard/issues/52) に記録する。

CADとPagesは空の出力先へ生成する。失敗した回は公開せず、Pages生成時に設計JSON・STL・組立STEPを同じ回の検証レポートのSHA-256と照合する。
