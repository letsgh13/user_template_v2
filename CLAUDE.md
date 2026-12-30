# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

# Demo Terraform na Azure (szkolenie)

Pracujesz w ograniczonej demo. Masz uprawnienia Contributor **tylko** na jednej,
już istniejącej grupie zasobów. Poświadczenia i nazwa RG są w zmiennych środowiskowych
(`ARM_*`, `TF_VAR_resource_group_name`, `TF_VAR_location`), więc nigdy ich nie wypisuj i nie
zapisuj do plików.

## Zasady

- Grupa zasobów **już istnieje**. Używaj `data "azurerm_resource_group" "main"`, nigdy `resource`.
- Wszystkie zasoby tworzysz w tej RG i w regionie z `var.location`. Nie wpisuj regionu na sztywno.
- Tagi bierz z RG: `tags = data.azurerm_resource_group.main.tags`.
- Nie zmieniaj `resource_provider_registrations = "none"` w `providers.tf`. Providery są zarejestrowane
  przez prowadzącego, a Twoja tożsamość nie ma do tego uprawnień.
- Dozwolone rozmiary VM: tylko `Standard_B1s` (1 vCPU). Limit vCPU na region dla całej subskrypcji to 10,
  więc **maksymalnie 1 VM na kursanta jednocześnie** — usuń poprzednią VM (`terraform destroy`), zanim stawiasz kolejną.
- Zakazane (polityka Azure zablokuje): Azure Firewall, Bastion, VPN/ExpressRoute Gateway, Application Gateway,
  NAT Gateway, AKS, Databricks, Synapse, Cosmos DB, Cognitive Services, Front Door/CDN. Uwaga: `plan` dla nich
  przechodzi, a odrzuca je dopiero `apply`. Inne regiony niż `var.location` też blokuje polityka.
- Nazwy storage account, Key Vault itp. muszą być globalnie unikalne. Dodaj losowy sufiks (`random_string`).
- Nie próbuj obchodzić uprawnień ani polityk. Przy `AuthorizationFailed` albo `RequestDisallowedByPolicy`
  zaproponuj tańsze lub mniejsze rozwiązanie albo powiedz użytkownikowi, że to blokada demo.
  `QuotaExceeded` zwykle oznacza, że VM już stoi (najpierw `destroy`). `AADSTS7000215` to wygasły sekret
  (ważny 7 dni), a nowy plik `.env` wydaje prowadzący.

## Sposób pracy

1. Zmień kod (`main.tf`, `variables.tf`, `outputs.tf`). Po każdej edycji hook uruchamia `fmt` i `validate`.
2. `terraform plan` (albo `/plan-review`, żeby dostać recenzję planu).
3. Pokaż użytkownikowi krótkie podsumowanie planu i poproś o zgodę.
4. `terraform apply` **bez** `-auto-approve`. Użytkownik zatwierdza go sam.
5. Zweryfikuj wynik (`terraform output`, `az resource list -g $TF_VAR_resource_group_name -o table`).

Odpowiadaj po polsku, zwięźle.

## Plan commitów

Pracujemy według planu wielocommitowego. Najpierw przejrzyj repozytorium i zaproponuj kolejność commitów.
Każdy commit ma mieć jeden cel, dać się osobno zrecenzować i pozostawić projekt w działającym stanie.
Commituj małe zmiany.

## Komendy

```bash
source ~/.tf-training/studentNN.env   # w każdej nowej sesji terminala (nie czytaj tego pliku)
terraform init
terraform fmt -check -recursive -diff && terraform validate   # to samo robi CI (tam: init -backend=false)
terraform plan
./scripts/login.sh                    # opcjonalnie: az login jako service principal (do `az resource list`)
python3 scripts/check.py              # ruff + terraform fmt/validate (--fix naprawia formatowanie)

pip install -r requirements-dev.txt          # pytest, pytest-cov, mutmut
pytest                                       # wszystkie testy
pytest --cov=scripts --cov-branch --cov-fail-under=80   # pokrycie jak w CI
mutmut run && python3 .github/scripts/mutation_score.py --min 60   # testy mutacyjne (Linux/macOS)
pytest test/test_plan_check.py               # jeden plik
pytest test/test_plan_check.py -k <nazwa>    # pojedynczy test
ruff check scripts test && ruff format --check scripts test        # jak w CI
terraform plan -out=tfplan && terraform show -json tfplan | python3 scripts/plan_check.py -   # plan vs zasady demo
pytest test/test_plan_check.py::test_second_vm_is_rejected_even_if_first_already_exists   # jeden test
```

`check.py` sprawdza ruffem tylko `scripts/` (CI także `test/`) i pomija narzędzia, których nie ma w PATH,
więc jego „OK” nie gwarantuje zielonego CI.

Testy Pythona (`pytest`, katalog `test/`) dotyczą tylko skryptów `scripts/check.py` i `scripts/plan_check.py`,
a CI uruchamia je w jobie `pytest`. Kod Terraform weryfikują `fmt` + `validate` + `plan`.
Wersja ruff nie jest przypięta. Job `pytest` w CI wymaga pokrycia co najmniej 80% i publikuje `coverage.xml` jako artefakt `coverage-report`.
Job `mutation` (po `pytest`) wymaga mutation score co najmniej 60%. Testy muszą ładować skrypty pod nazwą
`scripts.<nazwa>`, inaczej mutmut nie przypisze ich do mutantów.

## Architektura

- Płaski root module, bez podmodułów i bez zdalnego backendu. `terraform.tfstate` jest **śledzony w gicie**,
  więc lokalny `apply` zostawia zmodyfikowany plik w `git status`. Nie commituj go razem ze zmianami kodu.
  `*.tfstate.backup` jest ignorowany. Zasoby są podzielone na pliki
  tematyczne: `network.tf`, `security.tf` (`random_string.suffix`), `monitoring.tf` (action group; alert
  na usunięcie RG to zadanie dla kursantów), `main.tf` (`data` RG + output). Zmienne są w `variables.tf`, a `alert_email` w `monitoring.tf`.
- Job `apply` w `cd.yaml` commituje stan na osobną gałąź. Stan w repo może pochodzić od innego
  kursanta, więc przed `apply` sprawdź w planie nazwę RG. Stan może zawierać sekrety (np. klucze storage account),
  więc przejrzyj jego diff przed commitem.
- Pliki `*.disabled` (`vm.tf.disabled`, `storage.tf.disabled`) to gotowe, wyłączone przykłady ćwiczeń
  (VM nginx `Standard_B1s`, storage account). Terraform je ignoruje. Włączasz je przez usunięcie
  rozszerzenia `.disabled`. Pamiętaj o limicie 1 VM. `vm.tf` czyta klucz `~/.ssh/id_ed25519.pub` (musi istnieć)
  i ma własny VNet/NSG (port 80 otwarty). `storage.tf` bierze sufiks z `md5` ID grupy zasobów, a nie z `random_string`.
- Alert activity log (zadanie kursantów) ma `location = "global"`, więc jest jedynym wyjątkiem od zasady `var.location`.

## Automatyzacja w `.claude/`

- `settings.json`: allowlista read-only komend `terraform`/`az`. `apply`/`destroy` wymagają zgody (`ask`).
  Zablokowane są `az login/role/policy/provider`, `printenv`/`env` i odczyt `~/.tf-training/`.
- Hooki: `guard-terraform.sh` (PreToolUse) blokuje `apply`/`destroy` z flagą auto-approve. Dopasowuje tekst
  całego polecenia, więc daje fałszywe alarmy, gdy takie słowa są w treści heredoca. Nie wyłapuje też
  np. `terraform -chdir=. apply`, więc nie jest pełnym zabezpieczeniem. `tf-check.sh` (PostToolUse)
  robi `fmt` + `validate` po edycji `.tf` (wymaga `jq` i wcześniejszego `terraform init`).
- `/plan-review` uruchamia `terraform plan` i przekazuje wynik subagentowi `tf-reviewer` (tylko odczyt).
- `scripts/plan_check.py` ma na sztywno listę zakazanych typów zasobów, dozwolone regiony (`westeurope`, `global`),
  rozmiar `Standard_B1s` i limit 1 VM. Przy zmianie zasad demo zaktualizuj też ten skrypt i jego testy.
- `.devcontainer/` (Codespaces): Terraform, `az`, Python 3.11 i Claude Code. Poświadczenia `ARM_*` i `TF_VAR_*` pochodzą
  z Codespaces secrets, a nie z pliku `.env`. `.github/rulesets/protect-main.json` wymaga PR i 1 aprobaty do `main`.
- CI: `.github/workflows/ci.yaml` (joby: `check` = fmt + validate, `ruff`, `pytest` oraz `trivy config` dla HIGH/CRITICAL,
  na razie tylko raportujący, na PR/push do `main`). `cd.yaml` uruchamiany ręcznie (plan, potem apply za zatwierdzeniem w środowisku `production`;
  stan po `apply` wypycha na gałąź `chore/tfstate-<run_id>`, a PR otwiera człowiek).
  `codex-review.yaml` robi code review PR-a i bierze zasady z tego pliku. Wymaga sekretu `OPENAI_API_KEY`
  w repozytorium i pomija PR-y z forków.
- `INSTRUKCJE.md` to instrukcja dla kursanta (setup, zasady, typowe błędy). Przy zmianie zasad demo aktualizuj
  ją razem z tym plikiem, z `.claude/agents/tf-reviewer.md` i ze `scripts/plan_check.py` (ma na sztywno region
  `westeurope`, rozmiar VM, limit VM i zakazane typy).
