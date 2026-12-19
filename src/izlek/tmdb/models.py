"""Typed responses for the TMDb endpoints used by İzlek."""

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    """Ignore fields added by TMDb while validating fields we use."""

    model_config = ConfigDict(extra="ignore")


class ImageConfiguration(ApiModel):
    secure_base_url: str
    poster_sizes: list[str]
    backdrop_sizes: list[str]
    still_sizes: list[str] = Field(default_factory=list)
    profile_sizes: list[str] = Field(default_factory=list)


class Configuration(ApiModel):
    images: ImageConfiguration
    change_keys: list[str] = Field(default_factory=list)


class MovieSummary(ApiModel):
    id: int
    title: str
    original_title: str
    overview: str = ""
    poster_path: str | None = None
    backdrop_path: str | None = None
    release_date: str | None = None
    vote_average: float = 0.0
    vote_count: int = 0
    genre_ids: list[int] = Field(default_factory=list)


class TvSummary(ApiModel):
    id: int
    name: str
    original_name: str
    overview: str = ""
    poster_path: str | None = None
    backdrop_path: str | None = None
    first_air_date: str | None = None
    vote_average: float = 0.0
    vote_count: int = 0
    genre_ids: list[int] = Field(default_factory=list)


class MovieSearchResults(ApiModel):
    page: int
    results: list[MovieSummary]
    total_pages: int
    total_results: int


class TvSearchResults(ApiModel):
    page: int
    results: list[TvSummary]
    total_pages: int
    total_results: int


class Genre(ApiModel):
    id: int
    name: str


class PersonSummary(ApiModel):
    id: int
    name: str
    known_for_department: str = ""
    profile_path: str | None = None


class PersonDetail(PersonSummary):
    """The few profile fields needed to show a followed person."""


class PersonSearchResults(ApiModel):
    page: int
    results: list[PersonSummary]
    total_pages: int
    total_results: int


class DirectedMovieCredit(MovieSummary):
    job: str = ""


class DirectedTvCredit(TvSummary):
    job: str = ""


class CastMovieCredit(MovieSummary):
    character: str = ""


class CastTvCredit(TvSummary):
    character: str = ""


class PersonMovieCredits(ApiModel):
    id: int
    crew: list[DirectedMovieCredit] = Field(default_factory=list)
    cast: list[CastMovieCredit] = Field(default_factory=list)


class PersonTvCredits(ApiModel):
    id: int
    crew: list[DirectedTvCredit] = Field(default_factory=list)
    cast: list[CastTvCredit] = Field(default_factory=list)


class CollectionMembership(ApiModel):
    """TMDb franchise/collection summary attached to a movie detail."""

    id: int
    name: str
    poster_path: str | None = None
    backdrop_path: str | None = None


class CollectionDetail(ApiModel):
    """TMDb collection endpoint payload with ordered movie parts."""

    id: int
    name: str
    overview: str = ""
    poster_path: str | None = None
    backdrop_path: str | None = None
    parts: list[MovieSummary] = Field(default_factory=list)


class MovieDetail(MovieSummary):
    runtime: int | None = None
    genres: list[Genre] = Field(default_factory=list)
    original_language: str | None = None
    belongs_to_collection: CollectionMembership | None = None
    production_companies: list["ProductionCompany"] = Field(default_factory=list)
    production_countries: list["ProductionCountry"] = Field(default_factory=list)


class ProductionCompany(ApiModel):
    id: int
    name: str


class ProductionCountry(ApiModel):
    iso_3166_1: str
    name: str


class CastMember(ApiModel):
    id: int
    name: str
    character: str = ""
    order: int = 0
    profile_path: str | None = None


class CrewMember(ApiModel):
    id: int
    name: str
    job: str
    profile_path: str | None = None


class MovieCredits(ApiModel):
    id: int
    cast: list[CastMember] = Field(default_factory=list)
    crew: list[CrewMember] = Field(default_factory=list)


class Video(ApiModel):
    key: str
    site: str
    type: str
    name: str
    official: bool = False
    iso_639_1: str | None = None


class MovieVideos(ApiModel):
    id: int
    results: list[Video] = Field(default_factory=list)


class WatchProvider(ApiModel):
    provider_id: int
    provider_name: str
    logo_path: str | None = None


class WatchProviderRegion(ApiModel):
    link: str | None = None
    flatrate: list[WatchProvider] = Field(default_factory=list)
    free: list[WatchProvider] = Field(default_factory=list)
    ads: list[WatchProvider] = Field(default_factory=list)
    rent: list[WatchProvider] = Field(default_factory=list)
    buy: list[WatchProvider] = Field(default_factory=list)


class MovieWatchProviders(ApiModel):
    id: int
    results: dict[str, WatchProviderRegion] = Field(default_factory=dict)


class ExternalIds(ApiModel):
    """Cross-service ids from TMDb external_ids endpoints."""

    id: int | None = None
    imdb_id: str | None = None
    freebase_mid: str | None = None
    freebase_id: str | None = None
    tvdb_id: int | None = None
    tvrage_id: int | None = None
    wikidata_id: str | None = None
    facebook_id: str | None = None
    instagram_id: str | None = None
    twitter_id: str | None = None


class SeasonSummary(ApiModel):
    id: int
    season_number: int
    name: str
    episode_count: int = 0
    poster_path: str | None = None
    air_date: str | None = None


class TvDetail(TvSummary):
    episode_run_time: list[int] = Field(default_factory=list)
    number_of_seasons: int = 0
    number_of_episodes: int = 0
    seasons: list[SeasonSummary] = Field(default_factory=list)
    genres: list[Genre] = Field(default_factory=list)
    original_language: str | None = None
    last_air_date: str | None = None
    status: str = ""
    next_episode_to_air: "NextEpisode | None" = None
    created_by: list["Creator"] = Field(default_factory=list)
    production_companies: list[ProductionCompany] = Field(default_factory=list)
    production_countries: list[ProductionCountry] = Field(default_factory=list)


class Creator(ApiModel):
    id: int
    name: str


class Episode(ApiModel):
    id: int
    episode_number: int
    name: str
    original_name: str | None = None
    overview: str = ""
    air_date: str | None = None
    runtime: int | None = None
    still_path: str | None = None
    episode_type: str | None = None
    vote_average: float = 0.0
    vote_count: int = 0


class NextEpisode(Episode):
    """TMDb's `next_episode_to_air`: one dated episode with its season."""

    season_number: int
    name: str = ""


class SeasonDetail(ApiModel):
    id: int
    season_number: int
    name: str
    overview: str = ""
    poster_path: str | None = None
    air_date: str | None = None
    episodes: list[Episode]


class FindMovie(ApiModel):
    """A movie row from ``/find`` (only the fields used by imports)."""

    id: int
    title: str = ""
    release_date: str | None = None


class FindTv(ApiModel):
    """A TV show row from ``/find``."""

    id: int
    name: str = ""
    first_air_date: str | None = None


class FindEpisode(ApiModel):
    """A TV episode row from ``/find``; ``show_id`` is the parent series."""

    id: int
    show_id: int
    season_number: int
    episode_number: int
    name: str = ""


class FindResults(ApiModel):
    """TMDb ``/find/{external_id}`` response for an IMDb id."""

    movie_results: list[FindMovie] = []
    tv_results: list[FindTv] = []
    tv_episode_results: list[FindEpisode] = []
