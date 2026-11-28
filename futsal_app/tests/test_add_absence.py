from datetime import datetime

from django.urls import reverse

from games.helpers import game_helper

from games.models import (
    BookingHistoryForGame,
    Game,
    Player,
    PlayerStatus,
    StatusChoices,
)

from .base import BaseTestCase


class SimpleAddAbsenceTest(BaseTestCase):

    def test_add_absence_creates_records(self):
        player = Player.objects.get(user=self.user_1_per)

        game = Game.objects.create(
            when=datetime(2025, 11, 16), description="Game for absence test"
        )

        BookingHistoryForGame.objects.create(
            game=game, player=player, status=StatusChoices.PLANNED
        )

        data = {
            "player": player.pk,
            "date_start": "2025-11-15",
            "date_end": "2025-11-20",
            "status": "resting",
            "description": "Simple absence test",
        }
        self.client.force_login(self.superuser)
        url = reverse("add_absence_url")
        response = self.client.post(url, data)

        self.assertEqual(response.status_code, 302)

        self.assertTrue(PlayerStatus.objects.filter(player=player).exists())
        status_obj = PlayerStatus.objects.get(player=player)
        self.assertEqual(status_obj.status, StatusChoices.RESTING)

        booking_obj = BookingHistoryForGame.objects.filter(
            player=player, game=game
        ).last()
        self.assertIsNotNone(booking_obj)
        self.assertEqual(booking_obj.status, StatusChoices.CANCELLED)

    def test_creating_new_game_does_not_reapply_absence_to_existing_games(self):
        player = Player.objects.get(user=self.user_1_per)
        self.client.force_login(self.superuser)

        first_game = Game.objects.create(
            when=datetime(2025, 11, 16), description="First game"
        )
        BookingHistoryForGame.objects.create(
            game=first_game, player=player, status=StatusChoices.PLANNED
        )

        self.client.post(
            reverse("add_absence_url"),
            {
                "player": player.pk,
                "date_start": "2025-11-15",
                "date_end": "2025-12-31",
                "status": "resting",
                "description": "Long absence",
            },
        )
        bookings_before = BookingHistoryForGame.objects.filter(
            player=player, game=first_game
        ).count()

        for when in ["2025-11-23", "2025-11-30"]:
            self.client.post(
                "/games/add_game",
                {"when": when, "status": "Planned", "set_players": "on"},
            )

        # The first game must not get any new entries for the absent player
        self.assertEqual(
            BookingHistoryForGame.objects.filter(
                player=player, game=first_game
            ).count(),
            bookings_before,
        )

        # Each new game: player planned, then cancelled once by the absence
        for game in Game.objects.exclude(pk=first_game.pk):
            statuses = list(
                BookingHistoryForGame.objects.filter(player=player, game=game)
                .order_by("creation_date", "id")
                .values_list("status", flat=True)
            )
            self.assertEqual(
                statuses, [StatusChoices.PLANNED, StatusChoices.CANCELLED]
            )

    def test_absence_does_not_duplicate_already_cancelled_status(self):
        player = Player.objects.get(user=self.user_1_per)
        game = Game.objects.create(when=datetime(2025, 11, 16))
        BookingHistoryForGame.objects.create(
            game=game, player=player, status=StatusChoices.CANCELLED
        )

        game_helper.apply_status_to_games_in_range(
            player, [game], StatusChoices.RESTING
        )

        self.assertEqual(
            BookingHistoryForGame.objects.filter(player=player, game=game).count(),
            1,
        )
