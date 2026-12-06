"""
El inicio de sesión debe verificar la clave UNA sola vez.

Antes, user_login validaba el AuthenticationForm (que ya llama authenticate)
y luego volvía a llamar authenticate(): el hash de la clave se calculaba dos
veces (~0,4 s en vez de ~0,2 s). Hallado en la prueba de carga de 2026-12-05.
"""
from unittest.mock import patch

import pytest
from django.contrib.auth.hashers import check_password as check_password_real
from django.urls import reverse

from tests.factories import UserFactory


@pytest.mark.django_db
class TestLoginUnaVerificacion:

    def test_login_correcto_verifica_la_clave_una_vez(self, client):
        user = UserFactory(password='ClaveSegura123!')
        with patch('django.contrib.auth.base_user.check_password',
                   side_effect=check_password_real) as verificar:
            response = client.post(reverse('core:login'),
                                   {'username': user.username, 'password': 'ClaveSegura123!'})
        assert response.status_code == 302
        assert response.url == reverse('core:dashboard')
        assert verificar.call_count == 1

    def test_clave_incorrecta_no_inicia_sesion(self, client):
        user = UserFactory(password='ClaveSegura123!')
        response = client.post(reverse('core:login'),
                               {'username': user.username, 'password': 'otra'})
        assert response.status_code == 200
        assert '_auth_user_id' not in client.session
