from django import template

register = template.Library()

@register.simple_tag(takes_context = True)
def active(context, *url_names):
    """
    Mark the navigation link of the current page, e.g. {% active 'programs' 'program_detail' %}
    """
    match = getattr(context.get('request'), 'resolver_match', None)
    return 'active' if match and match.url_name in url_names else ''
