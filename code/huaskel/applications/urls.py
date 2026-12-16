from django.urls import path

from . import views

app_name = 'applications'

urlpatterns = [
    path('home/', views.home, name = 'home'),

    path('programs/', views.programs, name = 'programs'),
    path('programs/<int:pk>/', views.programDetail, name = 'program_detail'),
    path('programs/<int:pk>/template/', views.programTemplate, name = 'program_template'),
    path('programs/<int:pk>/apply/', views.apply, name = 'apply'),

    path('applications/', views.myApplications, name = 'my_applications'),
    path('applications/<int:pk>/', views.applicationDetail, name = 'application_detail'),
    path('applications/<int:pk>/edit/', views.applicationEdit, name = 'application_edit'),
    path('applications/<int:pk>/delete/', views.applicationDelete, name = 'application_delete'),
    path('applications/<int:pk>/document/', views.applicationFile, name = 'application_file'),

    path('portfolio/', views.portfolio, name = 'portfolio'),
    path('portfolio/<str:kind>/add/', views.portfolioAdd, name = 'portfolio_add'),
    path('portfolio/<str:kind>/<int:pk>/delete/', views.portfolioDelete, name = 'portfolio_delete'),
    path('portfolio/<str:kind>/<int:pk>/document/', views.documentFile, name = 'document_file'),

    path('evaluation/', views.evaluationList, name = 'evaluation_list'),
    path('evaluation/<int:pk>/', views.evaluationDetail, name = 'evaluation_detail'),

    path('manage/applications/', views.manageList, name = 'manage_list'),
    path('manage/applications/<int:pk>/', views.manageDetail, name = 'manage_detail'),
    path('manage/programs/', views.managePrograms, name = 'manage_programs'),
    path('manage/programs/add/', views.manageProgramEdit, name = 'manage_program_add'),
    path('manage/programs/<int:pk>/', views.manageProgramEdit, name = 'manage_program_edit'),
]
