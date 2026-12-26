"""Regression cases for assisted review. Native sign-off is still required."""
import json
from pathlib import Path

LOCALES = Path(__file__).resolve().parents[1] / "kidontrack/static/locales"


def strings(code):
    return json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))


def test_recovery_and_next_task_wording():
    # Earlier drafts confused retry with withdrawal, and next task with treatment.
    reviewed = {
        "bg": ("Опитай отново", "Следваща задача"),
        "bs": ("Pokušaj ponovo", "Sljedeći zadatak"),
        "ca": ("Torna-ho a provar", "Tasca següent"),
        "cs": ("Zkusit znovu", "Další úkol"),
        "da": ("Prøv igen", "Næste opgave"),
        "de": ("Erneut versuchen", "Nächste Aufgabe"),
        "el": ("Δοκίμασε ξανά", "Επόμενη εργασία"),
        "en": ("Retry", "Next task"),
        "es": ("Reintentar", "Siguiente tarea"),
        "et": ("Proovi uuesti", "Järgmine ülesanne"),
        "fi": ("Yritä uudelleen", "Seuraava tehtävä"),
        "fr": ("Réessayer", "Prochaine tâche"),
        "gl": ("Téntao de novo", "Seguinte tarefa"),
        "hr": ("Pokušaj ponovno", "Sljedeći zadatak"),
        "hu": ("Újrapróbálkozás", "Következő feladat"),
        "it": ("Riprova", "Prossima attività"),
        "lb": ("Nach eng Kéier probéieren", "Nächst Aufgab"),
        "lt": ("Bandyti dar kartą", "Kita užduotis"),
        "lv": ("Mēģināt vēlreiz", "Nākamais uzdevums"),
        "mk": ("Обиди се повторно", "Следна задача"),
        "mt": ("Erġa’ pprova", "Il-kompitu li jmiss"),
        "nl": ("Opnieuw proberen", "Volgende taak"),
        "no": ("Prøv igjen", "Neste oppgave"),
        "pl": ("Spróbuj ponownie", "Następne zadanie"),
        "pt": ("Tentar novamente", "Próxima tarefa"),
        "ro": ("Încearcă din nou", "Următoarea sarcină"),
        "ru": ("Повторить попытку", "Следующая задача"),
        "sk": ("Skúsiť znova", "Ďalšia úloha"),
        "sl": ("Poskusi znova", "Naslednja naloga"),
        "sq": ("Provo përsëri", "Detyra e radhës"),
        "sr": ("Покушај поново", "Следећи задатак"),
        "sv": ("Försök igen", "Nästa uppgift"),
        "tr": ("Tekrar dene", "Sonraki görev"),
        "uk": ("Спробувати ще раз", "Наступне завдання"),
    }
    assert set(reviewed) == {row["code"] for row in strings("manifest")["languages"]}
    for code, expected in reviewed.items():
        labels = strings(code)
        assert (labels["Réessayer"], labels["Prochaine tâche"]) == expected, code
        assert labels["Réessayer"] not in (labels["Annuler"], labels["Déconnexion"]), code


def test_create_and_edit_actions_are_unambiguous():
    actions = (
        ("Nouvelle tâche", "Modifier la tâche"),
        ("Nouvelle routine", "Modifier la routine"),
        ("Nouveau compte", "Modifier le compte"),
    )
    for row in strings("manifest")["languages"]:
        code = row["code"]
        labels = strings(code)
        for create, edit in actions:
            assert labels["+ " + create] == "+ " + labels[create], (code, create)
            assert labels[create] != labels[edit], (code, edit)
        assert labels["occ_edit"] != labels["edit_event"], code
        assert labels["sync_conflict"] != labels["synced"], code
