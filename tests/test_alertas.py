from unittest.mock import patch

import alertas


def disponiveis(*programas):
    return lambda nome: f"/usr/bin/{nome}" if nome in programas else None


def test_usa_notch_quando_existe():
    with patch("shutil.which", side_effect=disponiveis("notch", "notify-send")), \
         patch("subprocess.run") as run:
        alertas.alertar("Título", "Mensagem")

    assert run.call_args.args[0] == ["notch", "warn", "Título", "Mensagem"]


def test_cai_para_notify_send_sem_notch():
    with patch("shutil.which", side_effect=disponiveis("notify-send")), \
         patch("subprocess.run") as run:
        alertas.alertar("Título", "Mensagem")

    comando = run.call_args.args[0]
    assert comando[0] == "notify-send"
    assert comando[-2:] == ["Título", "Mensagem"]


def test_sem_desktop_imprime_no_terminal(capsys):
    with patch("shutil.which", return_value=None), \
         patch("subprocess.run") as run:
        alertas.alertar("Título", "Mensagem")

    run.assert_not_called()
    assert "[ALERTA] Título: Mensagem" in capsys.readouterr().out
