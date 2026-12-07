"""
Tablero y Panel de Decisiones con ?empresa_id=grupo-<id> (filtro del listado):
antes daban error 500; ahora redirigen a la matriz del grupo.
"""
import pytest
from django.urls import reverse

from tests.factories import UserFactory


@pytest.mark.django_db
@pytest.mark.parametrize('url_name', ['core:dashboard', 'core:panel_decisiones'])
def test_filtro_grupo_redirige_a_la_matriz(client, empresa_factory, url_name):
    matriz = empresa_factory()
    empresa_factory(empresa_matriz=matriz)
    client.force_login(UserFactory(is_superuser=True, is_staff=True, empresa=None))

    response = client.get(reverse(url_name) + f'?empresa_id=grupo-{matriz.id}')

    assert response.status_code == 302
    assert response.url == reverse(url_name) + f'?empresa_id={matriz.id}'
    assert client.get(response.url).status_code == 200


@pytest.mark.django_db
def test_filtro_raro_no_rompe_el_tablero(client):
    client.force_login(UserFactory(is_superuser=True, is_staff=True, empresa=None))
    response = client.get(reverse('core:dashboard') + '?empresa_id=abc', follow=True)
    assert response.status_code == 200
