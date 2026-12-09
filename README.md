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

### 動作要件・推奨機材（ハードウェア・OS・microSD）

| 項目 | 推奨スペック・仕様 | 備考 |
| :--- | :--- | :--- |
| **Raspberry Pi 本体** | **Raspberry Pi 4 Model B（2GB以上）** / **Raspberry Pi 5** | 64-bit 対応モデル（Pi 3B+ / Pi Zero 2 W でも動作可）。 |
| **推奨 OS** | **Raspberry Pi OS (Legacy, 64-bit) Lite**（Bookworm ベース） | モニター不要の常時稼働機のため軽量な Lite 版を推奨。 |
| **microSD カード** | **16GB 〜 32GB**（最低 **8GB** 以上 / Class 10・UHS-I 以上） | OS 本体と関連ライブラリ一式で約 3〜4GB を使用。 |
| **電源アダプター** | 各モデル公式推奨の安定した電源（Pi 4 は **5V / 3.0A** 以上） | 電力不足は USB オーディオ認識切れの原因になります。 |
| **オーディオ機器** | USB クラスコンプライアント対応インターフェース | Steinberg UR22C / M-Audio Duo 等（ドライバ不要）。 |

### 事前準備：Raspberry Pi Imager で OS を microSD カードに書き込む（初回から完全 Wi-Fi 接続する手順）

モニター・キーボード・LANケーブルを一切使わず、**初回起動の瞬間から Wi-Fi 接続と SSH ログインを成功させる**ための書き込み手順です。

1. **デバイス・OS・ストレージの選択**
   - PC に microSD カードを挿して公式ツール **Raspberry Pi Imager** を起動し、機種・**Raspberry Pi OS (Legacy, 64-bit) Lite（Bookworm ベース）**・microSD カードを選択します。
2. **ストレージ（microSD）選択後に自動で表示されるカスタマイズ設定を入力**
   - **Hostname（ホスト名）**：`karaoke-mic`（これで `ssh <設定したユーザー名>@karaoke-mic.local` で接続できます）
   - **Localisation（地域設定）**：タイムゾーンを **`Asia/Tokyo`**（東京）に設定します（これにより日本の Wi-Fi リージョン／チャンネル規制が自動適用されます）。
   - **User（ユーザー設定）**：任意のユーザー名（例：`your_user`）とパスワード（例：`YOUR_PASSWORD`）を設定します。
   - **Wi-Fi（無線LAN設定）**：ご自宅の Wi-Fi の SSID（`YOUR_WIFI_SSID`）とパスワード（`YOUR_WIFI_PASSWORD`）を入力します（**有線LANで接続する場合は、この項目はスキップ／空欄のままで構いません**。※ Pi 3B 無印など 2.4GHz 専用機の場合は 2.4GHz 帯の SSID を指定してください）。
   - **SSH（リモート接続）**：**SSH を有効化** し、**パスワード認証（Password authentication）** を選択して書き込みを開始します。
3. **書き込み完了後の起動（重要：ファイルは手動編集しない）**
   - 書き込み完了後、microSD カード内のシステムファイルは書き換えずにそのままラズパイへ挿し、電源を入れて **約 2〜3 分** 待ちます（内部でパーティション拡張と自動再起動が 1 回行われます）。

環境に合わせて、**パターンA** または **パターンB** のいずれかの手順でセットアップしてください。

<details>
<summary><b>📂 【クリックして展開】パターンA：Raspberry Pi OS から直接セットアップする方法（モニター・キーボード接続時）</b></summary>

### パターンA：Raspberry Pi OS から直接セットアップする方法
モニターとキーボードを接続した Raspberry Pi でターミナルを開き、以下のコマンドを順番に実行します。

```bash
git clone https://github.com/tmas0002/karaoke-mic-sender.git
cd karaoke-mic-sender
chmod +x install.sh

# 自動検出（DHCP）を使う場合は引数なしで実行（サーバーIPを固定したい場合のみ後ろにIPを指定）
./install.sh
```

#### 4. 動作確認（サービス稼働・サーバー接続ログの確認）
- インストール完了後、以下のコマンドでサービスが正常稼働（active (running)）しているか、およびカラオケサーバーへ接続（[WS] Connected）できたかを確認できます。

```bash
sudo systemctl status karaoke-mic.service --no-pager
sudo journalctl -u karaoke-mic.service -n 15 --no-pager
```

</details>

<details>
<summary><b>📂 【クリックして展開】パターンB：別のPCから SSH 経由でリモートセットアップする方法（ヘッドレス・推奨）</b></summary>

### パターンB：別のPC（Windows / Linux CLI 等）に microSD カードを挿して事前設定する方法
モニターやキーボードをラズパイに繋がない（ヘッドレス）環境向けのセットアップ手順です。

<details>
<summary><b>🔧 【クリックして展開】オプション：<code>wifi.conf</code> を <code>bootfs</code> 領域へ直接配置して Wi-Fi を切り替える場合</b></summary>

2. **書き込み済み microSD カードの `bootfs` 領域へ `wifi.conf` を直接配置する方法（任意）**
   - **Windows PC の場合**：microSD カードを挿すとエクスプローラーに認識される `bootfs`（または `boot`）ドライブ直下に、本リポジトリの `wifi.conf.example` を `wifi.conf` にリネームしてコピーし、メモ帳等で `WIFI_SSID` と `WIFI_PASS` を記入します（未設定・デフォルト値のままなら有線LAN動作になります）。
   - **Linux CLI の場合**：マウントされたブートパーティション（例：`/media/$USER/bootfs` や `/mnt/boot`）へ同様に `wifi.conf` を配置します。
```bash
     cp wifi.conf.example /media/\$USER/bootfs/wifi.conf
     nano /media/\$USER/bootfs/wifi.conf
```
#### `bootfs` 領域への `wifi.conf` 直接配置が役立つ具体的なパターン
- **ポータブル運用（持ち運び）**：自宅では有線LANで使い、友人宅やイベント会場へ持ち運ぶ時だけ PC のメモ帳等で `bootfs/wifi.conf` に現地の SSID・パスワードを記入して自動接続できます。
- **ルーター買い替え・パスワード変更時**：旧ルーターが無くなり SSH 接続できなくなった状態でも、microSD を PC に挿して `bootfs/wifi.conf` を書き換えるだけで画面を繋がずに復旧できます。
- **スマホの SD カードリーダーでの切り替え**：`bootfs` は汎用的な FAT32 形式のため、PC が無い場所でもスマホ用リーダーから編集してテザリング先へ繋ぎ変えられます。

</details>

#### 3. ラズパイ起動後のリモートインストール（PC から SSH 接続）
   - microSD カードをラズパイに挿して電源を入れ、手元の PC のターミナル（PowerShell / Linux 端末）から SSH ログインして以下を実行します。

```bash
 ssh <設定したユーザー名>@karaoke-mic.local
```

> ⚠️ **SSH ホスト鍵の警告が出た場合**：2台目や OS の焼き直し時に `WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!` と表示されて接続できない場合は、PC 側のターミナルで 以下のコマンドを実行して古い鍵を削除してから再接続してください。

```bash
ssh-keygen -R karaoke-mic.local
```

2. ラズパイにログインしたら、以下のインストールコマンドを実行します。

```bash
sudo apt-get update && sudo apt-get install -y git
     git clone https://github.com/tmas0002/karaoke-mic-sender.git
     cd karaoke-mic-sender
     chmod +x install.sh
     ./install.sh
```

#### 4. 動作確認（サービス稼働・サーバー接続ログの確認）
- インストール完了後、以下のコマンドでサービスが正常稼働（active (running)）しているか、およびカラオケサーバーへ接続（[WS] Connected）できたかを確認できます。

```bash
sudo systemctl status karaoke-mic.service --no-pager
sudo journalctl -u karaoke-mic.service -n 15 --no-pager
```
</details>

<details>
<summary><b>🔧 【クリックして展開】オプション：SSH 経由やファイル編集で後から Wi-Fi を切り替える場合</b></summary>

## Wi-Fi 自動接続設定（任意機能・通常時は編集不要）

> 💡 **通常運用時は編集不要です**：Raspberry Pi Imager の設定で Wi-Fi を入力した場合や有線LANで運用する場合は、`wifi.conf` を編集しなくてもそのまま動作します。

本機は **有線LAN** と **Wi-Fi（無線LAN）** のどちらでも動作します。

- **初期状態（有線LANモード）**：`/etc/karaoke-mic/wifi.conf` の `WIFI_SSID` がデフォルト値（`YOUR_WIFI_SSID`）または空欄のままの場合、Wi-Fi 接続処理をスキップして**有線LAN接続**として動作します。
- **Wi-Fi 接続に切り替える場合**：ラズパイ上の設定ファイル `/etc/karaoke-mic/wifi.conf` を編集し、ご自宅の SSID とパスワードを記入してサービスを再起動すると、起動時に自動で Wi-Fi へ接続します。

```bash
sudo nano /etc/karaoke-mic/wifi.conf
# WIFI_SSID=ご自宅のSSID
# WIFI_PASS=ご自宅のパスワード

sudo systemctl restart karaoke-mic.service
```


### 有線LAN運用中に、出先用の Wi-Fi 設定を事前に SSH で仕込んでおく方法

自宅では有線LANで運用しつつ、出先の Wi-Fi へ自動接続させたい場合は、SSH 経由で以下のコマンドを実行します。

> ※ コマンド内の **`<設定したユーザー名>`**・**`YOUR_WIFI_SSID`**・**`YOUR_WIFI_PASSWORD`** の3箇所をご自身の環境に合わせて適切な形に変更してからご利用ください。

```bash
ssh <設定したユーザー名>@karaoke-mic.local "printf 'WIFI_SSID=YOUR_WIFI_SSID\nWIFI_PASS=YOUR_WIFI_PASSWORD\n' | sudo tee /etc/karaoke-mic/wifi.conf > /dev/null && sudo chmod 600 /etc/karaoke-mic/wifi.conf"
```

- **有線LANモードに戻す場合**：以下のコマンドで設定を空にすると、次回起動時から有線LAN専用モードに戻ります。

```bash
ssh <設定したユーザー名>@karaoke-mic.local "printf 'WIFI_SSID=\nWIFI_PASS=\n' | sudo tee /etc/karaoke-mic/wifi.conf > /dev/null"
```
</details>

## 設定変更（環境変数）

`/etc/systemd/system/karaoke-mic.service` 内の環境変数で変更できます（変更後は `sudo systemctl daemon-reload && sudo systemctl restart karaoke-mic.service` を実行）。
- `KARAOKE_SERVER_HOST` : `karaoke-new` サーバーPCのIPアドレス
- `KARAOKE_SERVER_PORT` : WebSocketポート番号（デフォルト `7300`）
- `KARAOKE_DUET_MODE` : `true`（2本マイク `MIC1`/`MIC2`）/ `false`（1本マイク `MIC1` のみ）
- `KARAOKE_NOISE_GATE` : 無音判定しきい値（デフォルト `0.0018`）

## ログインID・パスワードの変更方法（セキュリティ対策）

公開リポジトリや設定例には必ずダミー値を使用し、ご自身のパスワードは外部に公開しないでください。

- **SSH ログイン後に変更する場合（推奨）**：ラズパイへ SSH 接続した状態で `passwd` コマンドを実行し、新しいパスワードを設定します。
- **microSD の `userconf.txt` で事前設定する場合**：Linux / WSL / Git Bash 等で `echo 'YOUR_PASSWORD' | openssl passwd -6 -stdin` を実行して SHA-512 ハッシュを生成し、`bootfs` ドライブ直下に `userconf.txt` として `your_user:6generated_hash_here` の形式で保存します。
- **SSH ホスト鍵の警告が出た場合**：2台目や再セットアップ時に `REMOTE HOST IDENTIFICATION HAS CHANGED!` と表示された場合は、PC側で `ssh-keygen -R karaoke-mic.local` を実行してから再接続してください。

## ライセンス・著作権・免責事項

- 本プログラムは **Google Gemini** を活用して開発されたオープンソースソフトウェア（OSS）です。個人利用・学習目的での改変や利用は自由に行っていただけます。
- 万が一、本リポジトリ内のコードや表記等に著作権侵害や権利上の問題がございましたら、Issues 等よりご連絡いただければ速やかに該当箇所の修正またはリポジトリの削除対応を行います。
- 本ソフトウェアは作成者の趣味の産物として無保証で公開しています。サポート対応は原則行っておらず、改善や機能追加についても「気が向いたらやるかもしれないし、やらないかもしれない」というスタンスで自由に開発しておりますので、あらかじめご了承ください。
- **開発体制および保証に関する重要な免責事項**：本リポジトリ内のソースコード・設計・実装・設定ファイルおよび `README.md`・`SETUP.md` 等のドキュメント類をはじめ、**公開されている制作物のすべては、**作成者が Google Gemini に開発・執筆を委ねて生成したものであり、作成者自身によるコードや記載内容の精査・正確性の確認・動作および安全性の検証は一切行っておりません。本ソフトウェアやドキュメントの記載内容・利用によって生じた不具合・誤り・セキュリティ上の問題・損害等について作成者は一切の保証およびサポートを行えず、問題が発生した際に対応できる範囲も原則として**本リポジトリの公開停止（非公開化・削除）のみ**となりますので、あらかじめご了承のうえ自己責任にてご利用ください。
