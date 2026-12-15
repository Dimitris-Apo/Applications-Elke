from django import forms

class SearchableCheckboxList(forms.widgets.ChoiceWidget):
    """
    Checkboxes in a scrolling list with a search box. Rows that do not match
    are only hidden, so a search never drops a ticked choice when the form
    is saved
    """
    allow_multiple_selected = True
    input_type = 'checkbox'
    template_name = 'applications/widgets/searchable_checkbox_list.html'
    option_inherits_attrs = False

    class Media:
        css = {'all': ('applications/searchable-list.css',)}
        js = ('applications/searchable-list.js',)

    def use_required_attribute(self, initial):
        # A required attribute would make the browser demand every checkbox
        return False

    def value_from_datadict(self, data, files, name):
        getter = getattr(data, 'getlist', data.get)
        return getter(name)

    def value_omitted_from_data(self, data, files, name):
        # An empty list of checkboxes sends nothing, which still means none
        return False
