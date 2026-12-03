from dishka import BaseScope, Provider, Scope, provide, provide_all
from dishka.dependency_source import CompositeDependencySource

from kop.application.commands.auth.change_password import ChangePassword
from kop.application.commands.auth.change_username import ChangeUsername
from kop.application.commands.auth.login import Login
from kop.application.commands.auth.logout import Logout
from kop.application.commands.auth.logout_everywhere import LogoutEverywhere
from kop.application.commands.auth.revoke_own_session import RevokeOwnSession
from kop.application.commands.media.upload_image import UploadImage
from kop.application.commands.posts.create_post import CreatePost
from kop.application.commands.posts.transitions import DeletePost, PublishPost, UnpublishPost
from kop.application.commands.posts.update_post import UpdatePost
from kop.application.commands.users.create_user import CreateUser
from kop.application.commands.users.delete_user import DeleteUser
from kop.application.commands.users.reset_password import ResetPassword
from kop.application.commands.users.revoke_user_sessions import RevokeUserSessions
from kop.application.commands.users.update_user import UpdateUser
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.media.image_inspector import IImageInspector
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.application.queries.auth.get_current_user import GetCurrentUser
from kop.application.queries.auth.list_own_sessions import ListOwnSessions
from kop.application.queries.media.get_media_file import GetMediaFile
from kop.application.queries.posts.get_post import GetPost
from kop.application.queries.posts.list_posts import ListPosts
from kop.application.queries.public.get_published_post import GetPublishedPost
from kop.application.queries.public.list_published_posts import ListPublishedPosts
from kop.application.queries.users.get_user import GetUser
from kop.application.queries.users.list_users import ListUsers
from kop.application.services.access import AccessService
from kop.domain.identifiers import MediaId
from kop.main.config.media import MediaConfig


class AuthInteractorsProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    interactors: CompositeDependencySource = provide_all(
        Login,
        Logout,
        LogoutEverywhere,
        ChangePassword,
        ChangeUsername,
        RevokeOwnSession,
        GetCurrentUser,
        ListOwnSessions,
    )


class UserInteractorsProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    interactors: CompositeDependencySource = provide_all(
        CreateUser,
        UpdateUser,
        DeleteUser,
        ResetPassword,
        RevokeUserSessions,
        GetUser,
        ListUsers,
    )


class PostInteractorsProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    interactors: CompositeDependencySource = provide_all(
        CreatePost,
        UpdatePost,
        PublishPost,
        UnpublishPost,
        DeletePost,
        GetPost,
        ListPosts,
    )

    @provide
    def upload_image(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        media_repository: IMediaRepository,
        media_storage: IMediaStorage,
        image_inspector: IImageInspector,
        id_generator: IIdGenerator[MediaId],
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
        config: MediaConfig,
    ) -> UploadImage:
        return UploadImage(
            access=access,
            identity_provider=identity_provider,
            media_repository=media_repository,
            media_storage=media_storage,
            image_inspector=image_inspector,
            id_generator=id_generator,
            clock=clock,
            transaction_manager=transaction_manager,
            max_size_bytes=config.max_upload_bytes,
        )


class PublicInteractorsProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    interactors: CompositeDependencySource = provide_all(
        GetPublishedPost, ListPublishedPosts, GetMediaFile
    )
