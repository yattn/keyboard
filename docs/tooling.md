# ツール選定メモ

Phase 0ではPython標準ライブラリとPyYAMLだけで配列を検証・描画する。CAD、PCB、ZMKの統合は後続フェーズで実際に検証する。

| 候補 | 用途 | ライセンス・確認状況 |
|---|---|---|
| [PyYAML](https://pypi.org/project/PyYAML/) | YAML読み込み | MIT |
| [uv](https://docs.astral.sh/uv/guides/integration/docker/) | Python依存管理 | MIT / Apache-2.0 |
| [Ergogen](https://github.com/ergogen/ergogen) | 配列・基板生成 | MIT、フットプリントは別途確認 |
| [build123d](https://github.com/gumyr/build123d) | CAD生成 | Apache-2.0、依存は別途確認 |
| KiCad | PCB設計・検証 | 採用時にバージョンとライブラリの条件を確認 |
| ZMK | ファームウェア | 採用時にドライバーと依存の条件を確認 |

[参考記事](https://sizu.me/imaimai17468/posts/cve6x01isdfs)から共通設計データによる生成方針を参考にした。参考リポジトリのライセンスは未確認のため、コード・データは取り込まない。今回の配列生成処理は独立実装。

Python、uv、PyYAMLはバージョンタグまたはバージョン番号で固定した。コンテナイメージのダイジェスト固定と配布物のハッシュ固定は未対応。CAD・PCB・ZMKの組み合わせの動作確認は未実施。

## Phase 1のCAD環境

build123d 0.10.0（Apache-2.0、Python 3.10以上3.14未満）を採用する。[PyPI](https://pypi.org/project/build123d/0.10.0/)・[対応API](https://build123d.readthedocs.io/en/v0.10.0/)を参照。CAD専用イメージに分離し、Phase 0の軽量環境は維持する。build123d本体とPyYAMLのバージョンは固定するが、推移依存・aptパッケージ・イメージのダイジェストの固定は未対応。

OCP 7.8.1.1.post1とocp-gordon 0.2.2を追加で固定する。ocp-gordon 0.3系ではOCP 8のcollections APIを使うため、build123d 0.10.0のOCP 7.8環境でimportに失敗する。コンテナ構築時にimportと簡単なソリッド生成を確認する。その他の推移依存は未固定。
