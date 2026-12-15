# Общий пак сети HYPETRAIN

Один пак на все сервера (lobby, speedrun, spy, hideandseek, traitor, maniac). Пока у каждого режима
был свой пак, при каждом переходе клиент менял набор паков и перезагружал ресурсы (красный экран
Mojang). С одним паком Velocity видит, что пак с этим sha1 у игрока уже стоит, и не пересылает его -
перезагрузка только один раз, при входе в сеть.

## Как обновить

1. Правь текстуры в папках режимов (`lobby/`, `maniac/`, `hideandseek/`) - как раньше.
   3D-предметы лобби — в `lobby/*.bbmodel` (`burger.bbmodel` → `hypetrain:burger`); `build.sh` сам
   запускает `lobby/build_models.py`, который обновляет `lobby/assets`.
   Оружие дуэлей — в `weapons/`: модель правится в `weapons/flintlock.bbmodel`, потом
   `python3 weapons/bbmodel_to_java.py` пересоздаёт `weapons/assets` (положение в руке — словарь
   `DISPLAY` в этом скрипте).
   Предметы «Предателя» — в `traitor/`: модели `traitor/knife.bbmodel` (нож) и
   `traitor/syringe.bbmodel` (шприц) в формате Java Block/Item, положение в руке — вкладка Display
   в Blockbench. `build.sh` сам запускает `traitor/build_models.py`, который пересоздаёт
   `traitor/assets` (иконка шприца в инвентаре — адреналин Маньяка с зелёной жидкостью).
   `traitor/build-test.sh` + `serve-test.sh` — тестовый пак с мака без правки общего.
   Косметика и реквизит сети — в `cosmetics/`: модели `cosmetics/*.bbmodel` (`ushanka_2027.bbmodel`,
   `gift.bbmodel` и др.) в формате Java Block/Item. `build.sh` сам запускает
   `cosmetics/build_models.py`, который пересоздаёт `cosmetics/assets` (`hypetrain:cosmetic/<id>`).
2. `./network/build.sh` - соберёт `network/hypetrain-pack.zip` и напечатает sha1.
3. Закоммить и запушь репозиторий.
4. В `server.properties` **всех шести** Paper-серверов впиши новый `resource-pack-sha1` и поменяй
   хвост `?v=` в `resource-pack` (скрипт печатает готовую строку), `resource-pack-id` не меняется.
   Перезапусти их. sha1 обязан совпадать везде - иначе на переходе снова будет перезагрузка.

   Зачем `?v=`: raw.githubusercontent кеширует файл до 5 минут после пуша. По старому URL клиент
   получит старый zip, sha1 не совпадёт - «не удалось загрузить ресурспак». Новый `?v=` - новый URL,
   мимо кеша.

## IQ-тест лобби

`iq/` - фоны меню IQ-теста (352x222, режутся на половины по 176 - атлас шрифтов клиента 256x256),
картинки вопросов-головоломок (`iq/puzzles.py`), шрифты строк `hypetrain:iq_t<Y>` (ванильные картинки
шрифта, скопированные в `hypetrain:font/iq/`, с другим ascent; провайдер пробела - первым). `build.sh`
только копирует готовые `iq/assets`. После правок IQ: `python3 -I iq/build_iq_assets.py` (нужен ванильный
client.jar на маке; он же пишет `font-widths.txt` и `picture-questions.yml` в ресурсы LobbyMenuPlugin -
пересобрать плагин), затем `./network/build.sh`. Сборка падает, если шрифт нарушает ограничения клиента
(ascent > height, символ больше 256x256). `iq/preview_title.py` рисует экраны по JSON из `/iqadmin preview` -
проверка вёрстки без клиента. Пустая надпись «Инвентарь» (`container.inventory`) - в `assets/minecraft/lang`.

## Что тут своего

- `assets/hypetrain/font/fade.json` + `textures/font/fade.png` - символ `` шрифта
  `hypetrain:fade`: чёрный прямоугольник больше любого экрана. Им GameOrchestratorPlugin плавно
  затемняет экран при переходе между серверами.

- `assets/minecraft/textures/gui/title/background/panorama_*.png`, `menu_background.png` — чёрные, и
  пустые строки `connect.reconfiguring` / `multiplayer.downloadingTerrain` в `lang/`. Это фон и
  надписи экранов «Перенастройка» и «Загрузка территории», которые клиент сам показывает при смене
  сервера через Velocity (убрать их нельзя). С ними экраны просто чёрные и сливаются с затемнением.
  Главное меню не задевают: серверный пак выгружается при выходе с сервера.

## Компромиссы при склейке

- **Голод**: из пака маньяка берутся только прозрачные `food_*_hunger`; плагин маньяка вешает
  скрытый эффект Голода, поэтому шкала там не видна. В других режимах она пропадает, только пока у
  игрока настоящий эффект Голода (гнилая плоть и т.п.).
- **Riptide**: вихрь трезубца прозрачный во всех режимах, а не только в прятках.
