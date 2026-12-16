# Pen Linux para te ligares ao Mac

Pen de teste: **Linux Mint 22.3 Xfce**, em modo "live", gravada a partir do Mac.

## Arrancar num PC

1. Liga a pen e, ao ligar o PC, carrega na tecla do **menu de arranque**. Costuma ser F12 (Dell, Lenovo), F9 (HP), F8 (Asus), F11 (MSI) ou Esc.
2. Escolhe a pen (às vezes aparece como "UEFI: STORE N GO").
3. **Para guardar as alterações entre arranques (experimental):** no menu da pen, em cima de "Start Linux Mint", carrega em **e**.
   No fim da linha que tem `quiet splash`, junta ` persistent` e carrega em **F10**. Na primeira vez, o Linux cria uma partição
   no espaço livre da pen (cerca de 1 GB) e passa a guardar lá o que instalas e o login do Tailscale.
   Se não fizeres isto, tudo se perde quando desligas, e tens de repetir o passo seguinte de cada vez.
4. Liga-te à internet (ícone de rede no canto inferior direito).

## Instalar o Tailscale e o RustDesk (no Linux da pen)

Abre o **Terminal** (menu → Terminal) e cola tudo numa só linha:

```bash
curl -fsSL https://tailscale.com/install.sh | sh && wget -qO /tmp/rd.deb https://github.com/rustdesk/rustdesk/releases/download/1.5.5/rustdesk-1.5.5-x86_64.deb && sudo apt-get install -y /tmp/rd.deb && sudo tailscale up --hostname=pen-linux
```

Aparece um link: abre-o e inicia sessão com a **mesma conta do Tailscale** que usas no Mac. Depois:

- **RustDesk:** menu → Internet → RustDesk, escreve `100.70.59.102` no ID e usa a palavra-passe permanente do Mac.
- **Terminal do Mac:** `ssh vascojesus@100.70.59.102`

(O `setup-pen.sh` desta pasta faz o mesmo, para quando tiveres a pen definitiva com o repositório clonado.)

## Segurança

- A pen fica com acesso à tua rede Tailscale. **Se a perderes**, vai a login.tailscale.com → Machines,
  apaga o `pen-linux` e muda a palavra-passe do RustDesk.
- Ao contrário do Mac, **deixa a expiração da chave ligada** para a pen.
- Num computador que não é teu, desliga o RustDesk e o PC quando acabares.

## Pen definitiva (mais tarde)

O melhor é um SSD USB 3 de 64 GB ou mais, com uma **instalação completa** do Mint, encriptada (LUKS). Para isso arrancas a pen de teste num PC e
instalas o Mint *na pen nova* (escolhes-a como destino no instalador, com "Encriptar"). Fica rápido, guarda tudo e está protegido se a perderes.
⚠️ Faz isto num PC teu ou sem dados importantes: o instalador pode tentar escrever o arranque (GRUB) no disco interno.
Desligar o disco interno durante a instalação é a forma mais segura.
