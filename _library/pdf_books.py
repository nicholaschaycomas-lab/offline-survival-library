"""Which PDF files belong together as one book, and where each book goes. Used by organize.py and update_index.py.

To add a PDF of your own, such as a planting guide or plant list for your area, copy one of the rows below and change it.
A PDF that is not listed here is still indexed, as a book of its own; organize.py then says that it needs a folder.
"""
import re

MED, WATER, FARM, OUT, BUILD, POWER = ("1 Medicine and Emergency", "2 Water and Food", "3 Farming and Animals", "4 Self-Reliance and Outdoors",
                                       "5 Building, Repair and Crafts", "6 Energy, Electronics and Radio")

# short name -> (how the file names begin, title, topic, trust, description, folder)
PDF_BOOKS = {
    "wtnd-2025": ("WTND-2025-", "Where There Is No Doctor (2025)", "medicine", 1.7,
                  "Village health care handbook: first aid, illnesses, childbirth, medicines and doses", f"{MED}/Where There Is No Doctor (2025)"),
    "wtndentist-2024": ("WTNDentist-2024-", "Where There Is No Dentist (2024)", "medicine", 1.65,
                        "Dental care without a dentist: toothache, fillings, taking out teeth", f"{MED}/Where There Is No Dentist (2024)"),
    "army-first-aid-2026": ("ATP-4-02.11", "Army Casualty Response and First Aid (ATP 4-02.11, 2026)", "medicine", 1.55,
                            "Tactical combat casualty care and first aid", MED),
    "usda-canning": ("USDA-Canning-", "USDA Complete Guide to Home Canning (2015)", "food", 1.65,
                     "Safe home canning: times and pressures for fruit, vegetables, meat and pickles", f"{WATER}/USDA Home Canning Guide (2015)"),
    "who-water-emergencies": ("WHO-WEDC", "WHO Technical Notes on Water and Sanitation in Emergencies", "water", 1.6,
                              "Cleaning wells and tanks, treating water, latrines and hygiene in emergencies", WATER),
    "army-survival": ("FM21-76", "Army Survival Manual (FM 21-76)", "outdoors", 1.5,
                      "Survival in the field: shelter, water, food, fire, navigation, plants and hazards", OUT),
    "army-radio": ("FM24-18", "Army Single-Channel Radio Techniques (FM 24-18)", "radio", 1.15,
                   "Radio operation, antennas, propagation and field expedients", POWER),
    "ham-technician-2026": ("NCVEC-Technician", "Ham Radio Technician Exam Questions (2026-2030)", "radio", 0.9,
                            "Official question pool with answers for the Technician licence", POWER),
    "solar-pv-manual": ("SNV-Solar-PV", "Solar PV Training and Referral Manual", "energy", 1.25,
                        "Choosing, installing and maintaining small solar systems", POWER),
}

DOCTOR = ["Home Cures and Popular Beliefs", "Sicknesses That Are Often Confused", "How to Examine a Sick Person", "How to Take Care of a Sick Person",
          "Healing Without Medicines", "Right and Wrong Use of Modern Medicines", "Antibiotics: What They Are and How to Use Them",
          "How to Measure and Give Medicine", "Instructions and Precautions for Injections", "First Aid", "Nutrition: What to Eat to Be Healthy",
          "Prevention: How to Avoid Many Sicknesses", "Some Very Common Sicknesses", "Serious Illnesses That Need Special Medical Attention",
          "Skin Problems", "The Eyes", "The Teeth, Gums, and Mouth", "The Urinary System and the Genitals", "Information for Mothers and Midwives",
          "Family Planning", "Health and Sicknesses of Children", "Health and Sicknesses of Older People", "The Medicine Kit"]
DENTIST = ["Your Own Teeth and Gums", "Teaching Family and Friends in Your Community", "Teaching Children at School",
           "School Activities for Learning About Teeth and Gums", "Taking Care of Teeth and Gums", "Examination and Diagnosis",
           "Treating Some Common Problems", "Scaling Teeth", "Injecting Inside the Mouth", "How to Treat a Cavity", "Taking Out a Tooth",
           "HIV and Care of the Teeth and Gums"]
OTHER = {"green-pages-medicines": "Green Pages: Uses, Dosage and Precautions for Medicines", "index": "Index", "00b-contents-intro": "Contents",
         "00c-brown-pages-health-worker": "Words to the Village Health Worker"}


def book_of(name: str) -> str:
    """Short name of the book a PDF belongs to, or nothing."""
    return next((key for key, row in PDF_BOOKS.items() if name.startswith(row[0])), "")


def part_title(name: str) -> str:
    """What to call one file of a book that comes in several."""
    key = book_of(name)
    rest = re.sub(r"\.pdf$", "", name, flags=re.I)[len(PDF_BOOKS[key][0]):] if key else name
    chapter = re.fullmatch(r"ch(\d+)", rest)
    names = {"wtnd-2025": DOCTOR, "wtndentist-2024": DENTIST}.get(key)
    if chapter and names and int(chapter[1]) <= len(names):
        return f"Chapter {int(chapter[1])}: {names[int(chapter[1]) - 1]}"
    if key == "usda-canning":
        return "Guide " + rest.replace("-", ": ", 1).replace("-", " ")
    return OTHER.get(rest) or re.sub(r"^\d+\w?\s", "", re.sub(r"[-_]+", " ", rest)).strip().capitalize()
