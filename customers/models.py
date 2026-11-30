from django.db import models

class Customer(models.Model):
    class IdProof(models.TextChoices):
        AADHAAR = "AADHAAR", "Aadhaar"
        PASSPORT = "PASSPORT", "Passport"
        VOTER = "VOTER", "Voter ID"
        OTHER = "OTHER", "Other"
    name = models.CharField(max_length=160)
    phone = models.CharField(max_length=24)
    alternate_phone = models.CharField(max_length=24, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=16, blank=True)
    driving_license_number = models.CharField(max_length=50, blank=True)
    driving_license_expiry = models.DateField(null=True, blank=True)
    id_proof_type = models.CharField(max_length=16, choices=IdProof.choices, blank=True)
    id_proof_number = models.CharField(max_length=80, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        ordering = ["name", "id"]
        indexes = [models.Index(fields=["phone"]), models.Index(fields=["driving_license_number"])]
    def __str__(self):
        return self.name

