from django.contrib import admin
from .models import Video, Photo, News, Procurement, LocalAct, Legislation, Vacancy, ProcurementNotice, ProcurementNoticeStage

class BaseDocumentAdmin(admin.ModelAdmin):
    list_display = ['title', 'file_name', 'file_size', 'date', 'created_at']
    list_filter = ['date', 'created_at']
    search_fields = ['title', 'file_name']
    ordering = ['-date', '-created_at']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ['date', 'created_at']
    list_filter = ['date', 'created_at']
    ordering = ['-date', '-created_at']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(Photo)
class PhotoAdmin(admin.ModelAdmin):
    list_display = ['date', 'created_at']
    list_filter = ['date', 'created_at']
    ordering = ['-date', '-created_at']
    readonly_fields = ['id', 'created_at', 'updated_at']


@admin.register(News)
class NewsAdmin(admin.ModelAdmin):
    list_display = ['title_ru', 'title_ky', 'date', 'created_at']
    list_filter = ['date', 'created_at']
    search_fields = ['title_ru', 'title_ky', 'description_ru', 'description_ky']
    ordering = ['-date', '-created_at']
    readonly_fields = ['id', 'created_at', 'updated_at']
    
    fieldsets = (
        ('🇷🇺 Русский язык (обязательный)', {
            'fields': ('title_ru', 'description_ru'),
            'description': 'Основной язык новости'
        }),
        ('🇰🇬 Кыргыз тили (кошумча)', {
            'fields': ('title_ky', 'description_ky'),
            'description': 'Кыргызча котормосу (милдеттүү эмес)',
            'classes': ('collapse',)
        }),
        ('Общие настройки', {
            'fields': ('image', 'date'),
        }),
    )


@admin.register(Procurement)
class ProcurementAdmin(admin.ModelAdmin):
    list_display = ['number', 'contractNumber', 'supplier', 'type', 'method', 'status', 'date', 'amount']
    list_filter = ['type', 'method', 'status', 'date']
    search_fields = ['number', 'contractNumber', 'supplier']
    ordering = ['-date', '-created_at']
    readonly_fields = ['id', 'number', 'created_at', 'updated_at']


class ProcurementNoticeStageInline(admin.TabularInline):
    model = ProcurementNoticeStage
    extra = 0
    fields = ['kind', 'note', 'attachments', 'published_at']


@admin.register(ProcurementNotice)
class ProcurementNoticeAdmin(admin.ModelAdmin):
    list_display = ['id', 'title', 'kind', 'category', 'deadline', 'status', 'published_at']
    list_filter = ['status', 'kind', 'category']
    search_fields = ['title', 'description']
    readonly_fields = ['published_at', 'cancelled_at', 'created_at', 'updated_at']
    inlines = [ProcurementNoticeStageInline]


@admin.register(LocalAct)
class LocalActAdmin(BaseDocumentAdmin):
    pass


@admin.register(Legislation)
class LegislationAdmin(BaseDocumentAdmin):
    pass


@admin.register(Vacancy)
class VacancyAdmin(admin.ModelAdmin):
    list_display = ['title_ru', 'salary_from', 'salary_to', 'is_active', 'created_at']
    list_filter = ['is_active', 'created_at']
    list_editable = ['is_active']
    search_fields = ['title_ru', 'title_ky']
    ordering = ['-created_at']
    readonly_fields = ['id', 'created_at', 'updated_at']