"""Qt Quick application entry point."""

import logging
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QIcon, QWindow
from PySide6.QtQml import QQmlApplicationEngine

from izlek import __version__
from izlek.core.logging import configure_logging
from izlek.core.paths import app_paths
from izlek.db.engine import initialize_database
from izlek.metadata.registry import MetadataClientRegistry
from izlek.metadata.settings import MetadataSettings
from izlek.ui.background_provider import BackgroundProvider
from izlek.ui.controllers.awards_controller import AwardsController
from izlek.ui.controllers.backup_controller import BackupController
from izlek.ui.controllers.cache_controller import CacheController
from izlek.ui.controllers.continue_watching_controller import ContinueWatchingController
from izlek.ui.controllers.custom_lists_controller import CustomListsController
from izlek.ui.controllers.discover_controller import DiscoverController
from izlek.ui.controllers.favorites_controller import FavoritesController
from izlek.ui.controllers.franchises_controller import FranchisesController
from izlek.ui.controllers.locale_controller import LocaleController
from izlek.ui.controllers.metadata_settings_controller import MetadataSettingsController
from izlek.ui.controllers.movie_detail_controller import MovieDetailController
from izlek.ui.controllers.movie_library_controller import MovieLibraryController
from izlek.ui.controllers.people_controller import PeopleController
from izlek.ui.controllers.personal_media_controller import PersonalMediaController
from izlek.ui.controllers.quick_library_controller import QuickLibraryController
from izlek.ui.controllers.search_controller import SearchController
from izlek.ui.controllers.sidebar_controller import SidebarController
from izlek.ui.controllers.statistics_controller import StatisticsController
from izlek.ui.controllers.sync_controller import SyncController
from izlek.ui.controllers.tags_controller import TagsController
from izlek.ui.controllers.theme_controller import ThemeController
from izlek.ui.controllers.token_controller import TokenController
from izlek.ui.controllers.transfer_controller import TransferController
from izlek.ui.controllers.tv_detail_controller import TvDetailController
from izlek.ui.controllers.tv_library_controller import TvLibraryController
from izlek.ui.controllers.upcoming_controller import UpcomingController
from izlek.ui.controllers.year_review_controller import YearReviewController

_PACKAGE_DIR = Path(__file__).resolve().parent
_MAIN_QML = _PACKAGE_DIR / "ui/qml/Main.qml"
_GALLERY_QML = _PACKAGE_DIR / "ui/qml/ComponentsGallery.qml"
_APP_ICON = _PACKAGE_DIR / "resources/icons/izlek.svg"
_APP_ICON_PNGS = _PACKAGE_DIR / "resources/icons/app"
# Windows groups taskbar buttons by this ID. Without it a source run is shown
# as python.exe with Python's icon instead of İzlek's.
WINDOWS_APP_USER_MODEL_ID = "TeknolojiFilozoflari.Izlek"


def desktop_file_name(environ: dict[str, str] | None = None) -> str:
    """Desktop entry id; Flatpak installs it under the application id."""
    environ = os.environ if environ is None else environ
    return environ.get("FLATPAK_ID") or "izlek"


def app_icon() -> QIcon:
    """İzlek's logo at every size, from PNGs so no Qt SVG plugin is needed."""
    icon = QIcon()
    for path in sorted(_APP_ICON_PNGS.glob("izlek-*.png")):
        icon.addFile(str(path))
    if icon.isNull():
        icon = QIcon(str(_APP_ICON))
    return icon


def _set_windows_app_user_model_id() -> None:
    """Give the process its own taskbar identity before any window exists."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            WINDOWS_APP_USER_MODEL_ID
        )
    except (AttributeError, OSError):
        pass


def create_application(
    gallery: bool = False,
    token_controller: TokenController | None = None,
    search_controller: SearchController | None = None,
    movie_controller: MovieDetailController | None = None,
    tv_controller: TvDetailController | None = None,
    continue_controller: ContinueWatchingController | None = None,
    movie_library_controller: MovieLibraryController | None = None,
    tv_library_controller: TvLibraryController | None = None,
    favorites_controller: FavoritesController | None = None,
    custom_lists_controller: CustomListsController | None = None,
    discover_controller: DiscoverController | None = None,
    statistics_controller: StatisticsController | None = None,
    transfer_controller: TransferController | None = None,
    backup_controller: BackupController | None = None,
    cache_controller: CacheController | None = None,
    quick_library_controller: QuickLibraryController | None = None,
    personal_media_controller: PersonalMediaController | None = None,
    metadata_settings_controller: MetadataSettingsController | None = None,
    metadata_settings: MetadataSettings | None = None,
    theme_controller: ThemeController | None = None,
    tags_controller: TagsController | None = None,
    locale_controller: LocaleController | None = None,
    awards_controller: AwardsController | None = None,
    franchises_controller: FranchisesController | None = None,
    upcoming_controller: UpcomingController | None = None,
    people_controller: PeopleController | None = None,
    sidebar_controller: SidebarController | None = None,
    year_review_controller: YearReviewController | None = None,
    sync_controller: SyncController | None = None,
) -> tuple[QGuiApplication, QQmlApplicationEngine, QWindow]:
    """Load the QML shell and restore its saved size and maximized state."""
    _set_windows_app_user_model_id()
    application = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    application.setApplicationName("İzlek")
    application.setDesktopFileName(desktop_file_name())
    application.setWindowIcon(app_icon())

    shared_metadata = metadata_settings or MetadataSettings()
    settings_path = app_paths().config / "window.ini"
    if gallery:
        settings = None
    else:
        try:
            settings_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError:
            settings = None
        else:
            settings = QSettings(str(settings_path), QSettings.Format.IniFormat)

    def read_setting(key: str, default: int | bool, value_type: type) -> int | bool:
        if settings is None:
            return default
        return settings.value(key, default, type=value_type)

    engine = QQmlApplicationEngine()
    pictures = app_paths().data / "appearance"
    theme = theme_controller or ThemeController(
        settings=settings, parent=engine, folder=pictures
    )
    if theme.parent() is None:
        theme.setParent(engine)
    engine.rootContext().setContextProperty("themeController", theme)
    engine.addImageProvider("appearance", BackgroundProvider(pictures))
    locale = locale_controller or LocaleController(parent=engine)
    if locale.parent() is None:
        locale.setParent(engine)
    engine.rootContext().setContextProperty("i18n", locale)
    sidebar = sidebar_controller or SidebarController(settings=settings, parent=engine)
    if sidebar.parent() is None:
        sidebar.setParent(engine)
    engine.rootContext().setContextProperty("sidebarController", sidebar)
    if not gallery:
        controller = token_controller or TokenController(parent=engine)
        if controller.parent() is None:
            controller.setParent(engine)
        engine.rootContext().setContextProperty("tokenController", controller)
        application.aboutToQuit.connect(controller.close)
        search = search_controller or SearchController(parent=engine)
        if search.parent() is None:
            search.setParent(engine)
        engine.rootContext().setContextProperty("searchController", search)
        controller.tokenSaved.connect(search.refresh_token)
        application.aboutToQuit.connect(search.close)
        metadata_registry = MetadataClientRegistry(shared_metadata)
        movie = movie_controller or MovieDetailController(
            metadata_settings=shared_metadata,
            metadata_registry=metadata_registry,
            parent=engine,
        )
        if movie.parent() is None:
            movie.setParent(engine)
        engine.rootContext().setContextProperty("movieController", movie)
        controller.tokenSaved.connect(movie.refresh_token)
        application.aboutToQuit.connect(movie.close)
        tv = tv_controller or TvDetailController(
            metadata_settings=shared_metadata,
            metadata_registry=metadata_registry,
            parent=engine,
        )
        if tv.parent() is None:
            tv.setParent(engine)
        engine.rootContext().setContextProperty("tvController", tv)
        controller.tokenSaved.connect(tv.refresh_token)
        application.aboutToQuit.connect(tv.close)
        metadata = metadata_settings_controller or MetadataSettingsController(
            settings=shared_metadata,
            registry=metadata_registry,
            parent=engine,
        )
        if metadata.parent() is None:
            metadata.setParent(engine)
        engine.rootContext().setContextProperty("metadataSettingsController", metadata)
        continuing = continue_controller or ContinueWatchingController(parent=engine)
        if continuing.parent() is None:
            continuing.setParent(engine)
        engine.rootContext().setContextProperty("continueController", continuing)
        controller.tokenSaved.connect(continuing.refresh_token)
        application.aboutToQuit.connect(continuing.close)
        favorites = favorites_controller or FavoritesController(parent=engine)
        if favorites.parent() is None:
            favorites.setParent(engine)
        engine.rootContext().setContextProperty("favoritesController", favorites)
        application.aboutToQuit.connect(favorites.close)
        custom_lists = custom_lists_controller or CustomListsController(parent=engine)
        if custom_lists.parent() is None:
            custom_lists.setParent(engine)
        engine.rootContext().setContextProperty("customListsController", custom_lists)
        application.aboutToQuit.connect(custom_lists.close)
        controller.tokenSaved.connect(custom_lists.refresh_token)
        discover = discover_controller or DiscoverController(parent=engine)
        if discover.parent() is None:
            discover.setParent(engine)
        engine.rootContext().setContextProperty("discoverController", discover)
        controller.tokenSaved.connect(discover.refresh_token)
        application.aboutToQuit.connect(discover.close)
        statistics = statistics_controller or StatisticsController(parent=engine)
        if statistics.parent() is None:
            statistics.setParent(engine)
        engine.rootContext().setContextProperty("statisticsController", statistics)
        controller.tokenSaved.connect(statistics.refresh_token)
        application.aboutToQuit.connect(statistics.close)
        library = movie_library_controller or MovieLibraryController(parent=engine)
        if library.parent() is None:
            library.setParent(engine)
        engine.rootContext().setContextProperty("movieLibraryController", library)
        controller.tokenSaved.connect(library.refresh_token)
        application.aboutToQuit.connect(library.close)
        shows = tv_library_controller or TvLibraryController(parent=engine)
        if shows.parent() is None:
            shows.setParent(engine)
        engine.rootContext().setContextProperty("tvLibraryController", shows)
        controller.tokenSaved.connect(shows.refresh_token)
        application.aboutToQuit.connect(shows.close)
        transfer = transfer_controller or TransferController(parent=engine)
        if transfer.parent() is None:
            transfer.setParent(engine)
        engine.rootContext().setContextProperty("transferController", transfer)
        transfer.dataImported.connect(continuing.refresh)
        transfer.dataImported.connect(favorites.refresh)
        transfer.dataImported.connect(custom_lists.refresh)
        transfer.dataImported.connect(statistics.refresh)
        transfer.dataImported.connect(library.refresh)
        transfer.dataImported.connect(shows.refresh)
        transfer.dataImported.connect(search.refresh_visibility)
        application.aboutToQuit.connect(transfer.close)
        backup = backup_controller or BackupController(
            settings=settings, start_timers=not gallery, parent=engine
        )
        if backup.parent() is None:
            backup.setParent(engine)
        engine.rootContext().setContextProperty("backupController", backup)
        if not gallery:
            transfer.set_before_import(backup.backup_before_import)
        transfer.dataImported.connect(backup.refresh)
        backup.restoreRequested.connect(transfer.previewImport)
        locale.localeChanged.connect(backup.refresh)
        application.aboutToQuit.connect(backup.close)
        cache = cache_controller or CacheController(parent=engine)
        if cache.parent() is None:
            cache.setParent(engine)
        engine.rootContext().setContextProperty("cacheController", cache)
        for local_controller in (
            continuing,
            favorites,
            custom_lists,
            statistics,
            library,
            shows,
        ):
            cache.metadataExpired.connect(local_controller.refresh)
        transfer.dataImported.connect(cache.refresh)
        controller.tokenSaved.connect(cache.refresh)
        movie.libraryChanged.connect(cache.refresh)
        tv.libraryChanged.connect(cache.refresh)
        application.aboutToQuit.connect(cache.close)
        quick_library = quick_library_controller or QuickLibraryController(
            parent=engine
        )
        if quick_library.parent() is None:
            quick_library.setParent(engine)
        engine.rootContext().setContextProperty("quickLibraryController", quick_library)
        application.aboutToQuit.connect(quick_library.close)
        personal = personal_media_controller or PersonalMediaController(parent=engine)
        if personal.parent() is None:
            personal.setParent(engine)
        engine.rootContext().setContextProperty("personalController", personal)
        application.aboutToQuit.connect(personal.close)
        tags = tags_controller or TagsController(parent=engine)
        if tags.parent() is None:
            tags.setParent(engine)
        engine.rootContext().setContextProperty("tagsController", tags)
        application.aboutToQuit.connect(tags.close)
        tags.refresh()
        tags.dataChanged.connect(custom_lists.refresh)
        transfer.dataImported.connect(personal.refreshHidden)
        transfer.dataImported.connect(discover.refresh_preferences)
        transfer.dataImported.connect(tags.refresh)
        personal.dataChanged.connect(search.refresh_visibility)
        personal.dataChanged.connect(discover.refresh_preferences)
        for target in (library, shows):
            personal.dataChanged.connect(target.refresh)
        for source in (library, shows):
            source.libraryChanged.connect(search.refresh_visibility)
            source.libraryChanged.connect(quick_library.refresh)
            source.libraryChanged.connect(cache.refresh)
            for target in (
                library, shows, statistics, custom_lists, favorites, continuing,
            ):
                if target is not source:
                    source.libraryChanged.connect(target.refresh)
        transfer.dataImported.connect(quick_library.refresh)
        continuing.progressSaved.connect(statistics.refresh)
        continuing.progressSaved.connect(favorites.refresh)
        continuing.progressSaved.connect(quick_library.refresh)
        continuing.progressSaved.connect(search.refresh_visibility)
        continuing.progressSaved.connect(custom_lists.refresh)
        for detail_controller in (movie, tv):
            detail_controller.libraryChanged.connect(quick_library.refresh)
            detail_controller.libraryChanged.connect(search.refresh_visibility)
            for local_controller in (
                library, shows, statistics, custom_lists, favorites, continuing,
            ):
                detail_controller.libraryChanged.connect(local_controller.refresh)
        quick_library.libraryAdded.connect(cache.refresh)
        quick_library.libraryAdded.connect(search.refresh_visibility)
        for local_controller in (library, shows, statistics, custom_lists, favorites):
            quick_library.libraryAdded.connect(local_controller.refresh)
        awards = awards_controller or AwardsController(parent=engine)
        if awards.parent() is None:
            awards.setParent(engine)
        engine.rootContext().setContextProperty("awardsController", awards)
        controller.tokenSaved.connect(awards.refresh_token)
        locale.localeChanged.connect(awards.refresh_locale)
        transfer.dataImported.connect(awards.refresh)
        quick_library.libraryAdded.connect(awards.refresh)
        continuing.progressSaved.connect(awards.refresh)
        for source in (library, shows, movie, tv):
            source.libraryChanged.connect(awards.refresh)
        application.aboutToQuit.connect(awards.close)
        franchises = franchises_controller or FranchisesController(parent=engine)
        if franchises.parent() is None:
            franchises.setParent(engine)
        engine.rootContext().setContextProperty("franchisesController", franchises)
        controller.tokenSaved.connect(franchises.refresh_token)
        locale.localeChanged.connect(franchises.refresh_locale)
        franchises.listsChanged.connect(custom_lists.refresh)
        application.aboutToQuit.connect(franchises.close)
        upcoming = upcoming_controller or UpcomingController(
            metadata_settings=shared_metadata, parent=engine
        )
        if upcoming.parent() is None:
            upcoming.setParent(engine)
        engine.rootContext().setContextProperty("upcomingController", upcoming)
        controller.tokenSaved.connect(upcoming.refresh_token)
        locale.localeChanged.connect(upcoming.refresh_locale)
        # Library edits only re-read saved data; TMDb is asked from the page.
        transfer.dataImported.connect(upcoming.reload)
        quick_library.libraryAdded.connect(upcoming.reload)
        continuing.progressSaved.connect(upcoming.reload)
        for source in (shows, tv):
            source.libraryChanged.connect(upcoming.reload)
        application.aboutToQuit.connect(upcoming.close)
        year_review = year_review_controller or YearReviewController(parent=engine)
        if year_review.parent() is None:
            year_review.setParent(engine)
        engine.rootContext().setContextProperty("yearReviewController", year_review)
        controller.tokenSaved.connect(year_review.refresh_token)
        locale.localeChanged.connect(year_review.refresh_locale)
        transfer.dataImported.connect(year_review.refresh)
        application.aboutToQuit.connect(year_review.close)
        people = people_controller or PeopleController(parent=engine)
        if people.parent() is None:
            people.setParent(engine)
        engine.rootContext().setContextProperty("peopleController", people)
        controller.tokenSaved.connect(people.refresh_token)
        locale.localeChanged.connect(people.refresh_locale)
        # Library changes only change watched marks: read local data again.
        transfer.dataImported.connect(people.reload)
        quick_library.libraryAdded.connect(people.reload)
        continuing.progressSaved.connect(people.reload)
        for source in (library, shows, movie, tv):
            source.libraryChanged.connect(people.reload)
        people.libraryChanged.connect(search.refresh_visibility)
        people.libraryChanged.connect(quick_library.refresh)
        people.libraryChanged.connect(cache.refresh)
        people.libraryChanged.connect(awards.refresh)
        for local_controller in (
            library, shows, statistics, custom_lists, favorites, continuing,
        ):
            people.libraryChanged.connect(local_controller.refresh)
        application.aboutToQuit.connect(people.close)
        sync = sync_controller or SyncController(
            backup=backup.backup_before_sync, parent=engine
        )
        if sync.parent() is None:
            sync.setParent(engine)
        engine.rootContext().setContextProperty("syncController", sync)
        locale.localeChanged.connect(sync.changed)
        controller.tokenSaved.connect(sync.fillMetadata)
        application.applicationStateChanged.connect(sync.applicationStateChanged)
        # Records from other devices can touch every page that reads the library.
        for refresh in (
            continuing.refresh, favorites.refresh, custom_lists.refresh,
            statistics.refresh, library.refresh, shows.refresh, cache.refresh,
            search.refresh_visibility, personal.refreshHidden,
            discover.refresh_preferences, tags.refresh, quick_library.refresh,
            awards.refresh, upcoming.reload, year_review.refresh, people.reload,
            franchises.reload, backup.refresh,
        ):
            sync.dataChanged.connect(refresh)
        application.aboutToQuit.connect(sync.close)
        sync.start()
        engine.rootContext().setContextProperty("appVersion", __version__)
    qml_file = _GALLERY_QML if gallery else _MAIN_QML
    engine.load(QUrl.fromLocalFile(str(qml_file)))
    roots = engine.rootObjects()
    if not roots or not isinstance(roots[0], QWindow):
        raise RuntimeError(f"QML ana penceresi yüklenemedi: {qml_file}")

    window = roots[0]
    window.setIcon(application.windowIcon())
    window.resize(
        max(window.minimumWidth(), read_setting("window/width", 1280, int)),
        max(window.minimumHeight(), read_setting("window/height", 800, int)),
    )
    if read_setting("window/maximized", False, bool):
        window.showMaximized()
    else:
        window.show()

    def save_window_state() -> None:
        if settings is None:
            return
        maximized = bool(window.windowStates() & Qt.WindowState.WindowMaximized)
        settings.setValue("window/maximized", maximized)
        if not maximized:
            settings.setValue("window/width", window.width())
            settings.setValue("window/height", window.height())
        settings.sync()

    application.aboutToQuit.connect(save_window_state)
    return application, engine, window


def _start_logging() -> None:
    """Open the rotating log file and record uncaught errors for bug reports."""
    try:
        logger = configure_logging()
    except OSError:
        return  # A read-only state directory must not block the app.
    logger.info("İzlek %s başlatılıyor (%s)", __version__, sys.platform)
    previous_hook = sys.excepthook

    def log_uncaught(exc_type, exc, traceback) -> None:
        if not issubclass(exc_type, KeyboardInterrupt):
            logging.getLogger("izlek").critical(
                "Yakalanmamış hata", exc_info=(exc_type, exc, traceback)
            )
        previous_hook(exc_type, exc, traceback)

    sys.excepthook = log_uncaught


def main() -> int:
    """Start the desktop application."""
    package_smoke = "--package-smoke-test" in sys.argv[1:]
    if package_smoke:
        executable_dir = Path(sys.executable).resolve().parent
        for user_path in vars(app_paths()).values():
            resolved = user_path.resolve()
            if resolved == executable_dir or executable_dir in resolved.parents:
                raise RuntimeError(
                    f"Paket kullanıcı verisini uygulama yanına yazamaz: {resolved}"
                )
    _start_logging()
    database = initialize_database()
    try:
        application, engine, window = create_application(
            gallery="--gallery" in sys.argv[1:]
        )
        if package_smoke:
            QTimer.singleShot(250, application.quit)
        return application.exec()
    finally:
        database.dispose()
