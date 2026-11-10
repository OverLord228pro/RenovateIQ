import math
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from .models import (CatalogMaterial, MaterialCatalog, RenovationRequest, DesignerEstimateRequest, MaterialItem, Estimate, EstimatorAgentResponse)

class MaterialCalculationError(ValueError):
    """Для отдельной позиции не хватает данных для расчёта."""


DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent.parent / "renovateiq_materials.json"


def load_material_catalog(path: str | Path = DEFAULT_CATALOG_PATH) -> MaterialCatalog:
    """Загружает и проверяет JSON-каталог."""
    catalog_text = Path(path).read_text(encoding="utf-8-sig")
    return MaterialCatalog.model_validate_json(catalog_text)


def find_material(catalog: MaterialCatalog, material_id: str) -> CatalogMaterial:
    for material in catalog.materials:
        if material.id == material_id:
            if material.price.currency != "RUB":
                raise MaterialCalculationError(f"Цена «{material.name}» нужна в RUB.")
            return material

    raise MaterialCalculationError(f"В каталоге отсутствует материал {material_id}.")


def get_max_rate(material: CatalogMaterial, unit: str) -> Decimal:
    """Возвращает верхнюю границу единственной нормы в указанной единице."""
    rates = [rate for rate in material.consumption.rates if rate.unit == unit]
    if material.consumption.status != "specified" or len(rates) != 1:
        raise MaterialCalculationError(
            f"Для «{material.name}» нужна однозначная норма расхода в {unit}."
        )
    return rates[0].max


def make_material_item(
    material: CatalogMaterial,
    quantity: Decimal,
) -> MaterialItem:
    total_cost = (quantity * material.price.value).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )

    return MaterialItem(
        name=material.name,
        quantity=float(quantity),
        unit=material.price.sale_unit,
        price_per_unit=float(material.price.value),
        total_cost=float(total_cost),
        catalog_material_id=material.id,
    )


def make_packaged_item(
    material: CatalogMaterial,
    required_quantity: Decimal,
    package_unit: str,
    sale_unit: str,
) -> MaterialItem:
    package = material.package
    if (
        package is None
        or package.unit != package_unit
        or material.price.sale_unit != sale_unit
    ):
        raise MaterialCalculationError(
            f"Для «{material.name}» нужна фасовка в {package_unit} "
            f"и цена за единицу продажи «{sale_unit}»."
        )

    package_count = math.ceil(required_quantity / package.quantity)
    return make_material_item(material, Decimal(package_count))


def calculate_laminate_item(
    request: RenovationRequest,
    catalog: MaterialCatalog,
) -> MaterialItem:
    material = find_material(catalog, "laminat_32_klassa_8_mm")
    if material.price.sale_unit != "м²":
        raise MaterialCalculationError("Для ламината нужна цена за м².")

    quantity = request.floor_area * Decimal("1.10")
    return make_material_item(material, quantity)


def calculate_primer_item(
    request: RenovationRequest,
    catalog: MaterialCatalog,
) -> MaterialItem:
    material = find_material(catalog, "gruntovka_glubokogo_proniknoveniya_10_l")

    # В каталоге та же норма продублирована в мл/м².
    liters_per_m2 = get_max_rate(material, "л/м²")
    required_liters = request.wall_area * liters_per_m2
    return make_packaged_item(material, required_liters, "л", "канистра")


def calculate_putty_item(
    request: RenovationRequest,
    catalog: MaterialCatalog,
) -> MaterialItem:
    material = find_material(catalog, "shpaklevka_knauf_fugen_25_kg")

    # Для текущего JSON вторая норма Fugen относится к сплошному слою 1 мм.
    # Проверяем описание, потому что обе нормы записаны в кг/м².
    consumption = material.consumption
    if (
        consumption.status != "specified"
        or len(consumption.rates) != 2
        or consumption.rates[1].unit != "кг/м²"
        or "0,8–1,0 кг/м² при сплошном шпаклевании слоем 1 мм"
        not in consumption.description
        or consumption.rates[1].min != Decimal("0.8")
        or consumption.rates[1].max != Decimal("1.0")
    ):
        raise MaterialCalculationError(
            "Уточни норму Fugen для сплошного шпаклевания слоем 1 мм."
        )

    required_kg = request.wall_area * consumption.rates[1].max
    return make_packaged_item(material, required_kg, "кг", "мешок")


def calculate_paint_item(
    request: RenovationRequest,
    catalog: MaterialCatalog,
) -> MaterialItem:
    material = find_material(catalog, "kraska_interernaya_dlya_sten_10_l")
    if request.wall_area == 0:
        return make_packaged_item(material, Decimal(0), "л", "ведро")

    density = request.paint_density_kg_per_l
    if density is None:
        raise MaterialCalculationError(
            "Укажи плотность интерьерной краски в кг/л. "
            "В каталоге расход в г/м², а объём ведра в литрах."
        )

    grams_per_m2 = get_max_rate(material, "г/м²")
    required_kg = request.wall_area * grams_per_m2 * request.paint_layers / 1000
    required_liters = required_kg / density
    return make_packaged_item(material, required_liters, "л", "ведро")


def run_estimator(
    request: DesignerEstimateRequest,
    catalog: MaterialCatalog,
) -> EstimatorAgentResponse:
    """Рассчитывает материалы по работам, указанным в запросе."""
    renovation = RenovationRequest(
        project_name=request.project_name,
        **request.room.model_dump(),
        budget=request.budget,
        work_types=request.work_types,
        paint_layers=request.paint_layers,
        paint_density_kg_per_l=request.paint_density_kg_per_l,
    )

    calculators = {
        "укладка ламината": calculate_laminate_item,
        "грунтование стен": calculate_primer_item,
        "шпаклевание стен": calculate_putty_item,
        "покраска стен": calculate_paint_item,
    }

    materials: list[MaterialItem] = []
    unsupported_work_types: list[str] = []
    warnings: list[str] = []

    for work_type in renovation.work_types:
        calculator = calculators.get(work_type)
        if calculator is None:
            unsupported_work_types.append(work_type)
            continue

        try:
            materials.append(calculator(renovation, catalog))
        except MaterialCalculationError as error:
            warnings.append(f"{work_type.capitalize()} — {error}")

    if not materials:
        return EstimatorAgentResponse(
            status="no_estimate",
            project_name=renovation.project_name,
            budget=renovation.budget,
            unsupported_work_types=unsupported_work_types,
            warnings=warnings,
            message="Нет позиций, которые удалось рассчитать.",
        )

    total_cost = sum(
        (Decimal(str(item.total_cost)) for item in materials),
        start=Decimal(0),
    )
    estimate = Estimate(
        project_name=renovation.project_name,
        floor_area=float(renovation.floor_area),
        wall_area=float(renovation.wall_area),
        materials=materials,
        total_cost=float(total_cost),
    )

    is_partial = bool(unsupported_work_types or warnings)
    budget_remaining = None
    if renovation.budget is not None and not is_partial:
        budget_remaining = float((Decimal(str(renovation.budget)) - total_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    return EstimatorAgentResponse(
        status="partial" if is_partial else "ok",
        project_name=renovation.project_name,
        estimate=estimate,
        budget=renovation.budget,
        budget_remaining=budget_remaining,
        unsupported_work_types=unsupported_work_types,
        warnings=warnings,
        message="Сумма включает только указанные материалы. Работа мастеров, доставка и сопутствующие материалы не включены.",
    )