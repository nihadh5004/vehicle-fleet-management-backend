from django.http import FileResponse, Http404
from rest_framework.decorators import action

class DocumentDownloadMixin:
    @action(detail=True, methods=["get"], url_path="document")
    def download_document(self, request, pk=None):
        obj = self.get_object()
        document = obj.document
        if not document:
            raise Http404
        return FileResponse(document.open("rb"), as_attachment=True)
