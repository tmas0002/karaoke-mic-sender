# Karaoke USB Mic Pitch Sender (`karaoke-mic-sender`)

USBオーディオインターフェース（Steinberg UR22C / M-Audio Duo 等）に接続した有線／ワイヤレスマイクの音声からリアルタイムで音程（MIDIピッチ）と音量を解析し、カラオケ採点サーバー **[Jellyfin Karaoke Pro (`karaoke-new`)](https://github.com/tmas0002/karaoke-new)** へ WebSocket 送信する Raspberry Pi 用常時稼働システムです。

## カラオケシステム全体配線・接続図
- **実線（───▶）**：有線接続（ケーブル）
- **点線（┄┄┄▶）**：無線接続（Wi-Fi）
- **※ 音響機器（レーザーカラオケ本体）の代替について**：配線図では一例として「レーザーカラオケ本体・内蔵スピーカー」と記載していますが、**マイク入力端子（ミキシング機能・エコー機能等）が付いている機器であれば何でも代用可能**です（市販のカラオケ用ミキシングアンプ、マイク端子付きラジカセ・スピーカー、小型アナログミキサー＋お好みのスピーカーなどでも同様に遅延0msの同時ミキシング歌唱が可能です）。

```mermaid
flowchart TD
    MIC["マイク 1・2"] -->|マイクケーブル| AIF["オーディオインターフェース・UR22C / M-Audio Duo"]
    AIF -->|USB| RPI["ラズベリーパイ・karaoke-mic-sender"]
    RPI -->|有線LAN・WebSocket| SRV["カラオケサーバー・karaoke-new"]
    SRV -.->|Wi-Fi| PHONE["スマホリモコン・管理画面"]
    SRV -.->|Wi-Fi| STICK["ストリーミング端末（Fire TV / Android TV 等）"]
    STICK -->|HDMI| TV["テレビ画面・内蔵スピーカー"]
    TV -->|伴奏音声| L_AUDIO["音響部"]
    AIF -->|ダイレクトモニター出力・遅延0ms| L_MIC["マイク部"]

    subgraph LASER["レーザーカラオケ本体・内蔵スピーカー"]
        L_AUDIO
        L_MIC
    end
```

## `karaoke-new` との連携仕様

- **IP固定不要のカラオケサーバー自動検出（DHCP対応）**
  - 起動時および再接続時に同じ LAN 内のカラオケサーバー（デフォルトポート 7300）を自動スキャンして接続するため、サーバーPC・ラズパイともに固定IP設定なしで運用できます（環境変数 KARAOKE_SERVER_HOST による手動指定にも対応）。
- **WebRTC リアルタイム音質テストモニター対応**
  - karaoke-new 側の管理画面または TV 画面で「マイクテストモニター」を ON にした時のみ、ラズパイから MIC1・MIC2 の音声を WebRTC（Opusコーデック・48kHz）で直接ストリーミングし、サーバー到達音質やノイズレベルを滑らかな音声で確認できます（モニター OFF 時は超軽量の音程データのみ送信）。
- **専用スロットへの独立マッピング（全7マイク色分け対応）**
  - オーディオインターフェースの Left (`INPUT 1`) を **`MIC1`**、Right (`INPUT 2`) を **`MIC2`** として送信します。
  - `karaoke-new` 側の TV 画面・スマホリモコンの予約設定・採点エンジンでは、スマホリモコン側のマイク（`1P`〜`5P`）とは完全に分離された「有線マイク専用枠（`MIC1` / `MIC2`）」として認識され、全7スロット色分け表示や予約時のマイク指定・同時デュエット採点に対応します。
- **認証・強制ログアウトとの独立性**
  - `karaoke-new` 側に導入されたスマホリモコン用ワンタイムQR・4桁PINコード認証や、管理画面からの「全スマホ強制ログアウト（WebSocket即時切断）」を実行した場合でも、本機（ラズパイ）からの WebSocket 送信（`MIC1` / `MIC2`）は切断されず、常時採点待機状態を維持します。
- **対応オーディオインターフェース自動検出**
  - Steinberg UR22C および **M-Audio Duo** などの USB クラスコンプライアント機器を接続するだけで自動認識します（ドライバ不要）。
- **遅延ゼロのカラオケ機器併用設計**
  - オーディオインターフェースのダイレクトモニター出力をレーザーカラオケ本体［マイク部］へ直結することで、歌唱モニター遅延 0ms のエコー歌唱とリアルタイム精密採点を両立します。

## セットアップ方法

> 📖 **サーバー本体側の構築手順**：Jellyfin 連携や `.env` の設定方法は **[karaoke-new 詳細構築ガイド (`SETUP.md`)](https://github.com/tmas0002/karaoke-new/blob/main/SETUP.md)** をご覧ください。

環境に合わせて、**パターンA** または **パターンB** のいずれかの手順でセットアップしてください。

### パターンA：Raspberry Pi OS から直接セットアップする方法
モニターとキーボードを接続した Raspberry Pi でターミナルを開き、以下のコマンドを順番に実行します。

```bash
git clone https://github.com/tmas0002/karaoke-mic-sender.git
cd karaoke-mic-sender
chmod +x install.sh

# 自動検出（DHCP）を使う場合は引数なしで実行（サーバーIPを固定したい場合のみ後ろにIPを指定）
./install.sh
```

### パターンB：別のPC（Windows / Linux CLI 等）に microSD カードを挿して事前設定する方法
モニターやキーボードをラズパイに繋がない（ヘッドレス）環境向けのセットアップ手順です。

1. **OS 書き込み時の事前設定（Windows / Linux / macOS 共通）**
   - 手元の PC に microSD カードを挿し、公式ツール **Raspberry Pi Imager** で Raspberry Pi OS を書き込みます。
   - 書き込み前の「OS カスタマイズ（設定編集）」で **SSH の有効化**・**ユーザー名／パスワード**・（Wi-Fi 利用時は）**Wi-Fi の SSID／パスワード** を設定して書き込みます。
2. **書き込み済み microSD カードの `bootfs` 領域へ `wifi.conf` を直接配置する方法（任意）**
   - **Windows PC の場合**：microSD カードを挿すとエクスプローラーに認識される `bootfs`（または `boot`）ドライブ直下に、本リポジトリの `wifi.conf.example` を `wifi.conf` にリネームしてコピーし、メモ帳等で `WIFI_SSID` と `WIFI_PASS` を記入します（未設定・デフォルト値のままなら有線LAN動作になります）。
   - **Linux CLI の場合**：マウントされたブートパーティション（例：`/media/$USER/bootfs` や `/mnt/boot`）へ同様に `wifi.conf` を配置します。
     ```bash
     cp wifi.conf.example /media/\$USER/bootfs/wifi.conf
     nano /media/\$USER/bootfs/wifi.conf
     ```
3. **ラズパイ起動後のリモートインストール（PC から SSH 接続）**
   - microSD カードをラズパイに挿して電源を入れ、手元の PC のターミナル（PowerShell / Linux 端末）から SSH ログインして以下を実行します。
     ```bash
     ssh pi@karaoke-mic.local
     git clone https://github.com/tmas0002/karaoke-mic-sender.git
     cd karaoke-mic-sender
     chmod +x install.sh
     ./install.sh
     ```
## Wi-Fi 自動接続設定（有線LAN / 無線LAN 両対応）

本機は **有線LAN** と **Wi-Fi（無線LAN）** のどちらでも動作します。

- **初期状態（有線LANモード）**：`/etc/karaoke-mic/wifi.conf` の `WIFI_SSID` がデフォルト値（`YOUR_WIFI_SSID`）または空欄のままの場合、Wi-Fi 接続処理をスキップして**有線LAN接続**として動作します。
- **Wi-Fi 接続に切り替える場合**：ラズパイ上の設定ファイル `/etc/karaoke-mic/wifi.conf` を編集し、ご自宅の SSID とパスワードを記入してサービスを再起動すると、起動時に自動で Wi-Fi へ接続します。

```bash
sudo nano /etc/karaoke-mic/wifi.conf
# WIFI_SSID=ご自宅のSSID
# WIFI_PASS=ご自宅のパスワード

sudo systemctl restart karaoke-mic.service
```

## 設定変更（環境変数）

`/etc/systemd/system/karaoke-mic.service` 内の環境変数で変更できます（変更後は `sudo systemctl daemon-reload && sudo systemctl restart karaoke-mic.service` を実行）。
- `KARAOKE_SERVER_HOST` : `karaoke-new` サーバーPCのIPアドレス
- `KARAOKE_SERVER_PORT` : WebSocketポート番号（デフォルト `7300`）
- `KARAOKE_DUET_MODE` : `true`（2本マイク `MIC1`/`MIC2`）/ `false`（1本マイク `MIC1` のみ）
- `KARAOKE_NOISE_GATE` : 無音判定しきい値（デフォルト `0.0018`）

## ライセンス・著作権・免責事項

- 本プログラムは **Google Gemini** を活用して開発されたオープンソースソフトウェア（OSS）です。個人利用・学習目的での改変や利用は自由に行っていただけます。
- 万が一、本リポジトリ内のコードや表記等に著作権侵害や権利上の問題がございましたら、Issues 等よりご連絡いただければ速やかに該当箇所の修正またはリポジトリの削除対応を行います。
- 本ソフトウェアは作成者の趣味の産物として無保証で公開しています。サポート対応は原則行っておらず、改善や機能追加についても「気が向いたらやるかもしれないし、やらないかもしれない」というスタンスで自由に開発しておりますので、あらかじめご了承ください。
- **開発体制および保証に関する重要な免責事項**：本リポジトリ内のソースコード・設計・実装・設定ファイルおよび `README.md`・`SETUP.md` 等のドキュメント類をはじめ、**公開されている制作物のすべては、**作成者が Google Gemini に開発・執筆を委ねて生成したものであり、作成者自身によるコードや記載内容の精査・正確性の確認・動作および安全性の検証は一切行っておりません。本ソフトウェアやドキュメントの記載内容・利用によって生じた不具合・誤り・セキュリティ上の問題・損害等について作成者は一切の保証およびサポートを行えず、問題が発生した際に対応できる範囲も原則として**本リポジトリの公開停止（非公開化・削除）のみ**となりますので、あらかじめご了承のうえ自己責任にてご利用ください。

### �Z�b�g�A�b�v���̏d�v�⑫�i���@���؍ς݁j

- **����OS**�FRaspberry Pi Imager �ł� **Raspberry Pi OS (Legacy, 64-bit) Lite�iBookworm �x�[�X�j** ��I����Ă��������i�ŐV Trixie �ł� cloud-init �� userconfig.service ����������ꍇ������܂��j�B

- **SSH �z�X�g���̌x�����o���ꍇ**�F2��ڂ�Ă��������� `REMOTE HOST IDENTIFICATION HAS CHANGED!` ���o���ꍇ�́APC���� `ssh-keygen -R karaoke-mic.local` ����s���Ă���Đڑ����Ă��������B

- **git �R�}���h�������ꍇ**�FRaspberry Pi OS Lite �ł͏�����Ԃ� `git` ���������̂��߁A�N���[���O�� `sudo apt-get update && sudo apt-get install -y git` ����s���Ă��������B


### セットアップ時の重要補足（実機検証済み）
- **推奨OS**：Raspberry Pi Imager では **Raspberry Pi OS (Legacy, 64-bit) Lite（Bookworm ベース）** を選択してください（最新 Trixie では cloud-init と userconfig.service が競合する場合があります）。
- **SSH ホスト鍵の警告が出た場合**：2台目や焼き直し時に `REMOTE HOST IDENTIFICATION HAS CHANGED!` が出た場合は、PC側で `ssh-keygen -R karaoke-mic.local` を実行してから再接続してください。
- **git コマンドが無い場合**：Raspberry Pi OS Lite では初期状態で `git` が未導入のため、クローン前に `sudo apt-get update && sudo apt-get install -y git` を実行してください。
