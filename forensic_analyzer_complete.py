#!/usr/bin/env python3
"""
Advanced Multi-Format Forensic Metadata & GPS Extractor
Supports BOTH Single Files AND Directories
Handles: JPEG, PNG, HEIC/HEIF, TIFF, WebP, RAW formats (CR2, NEF, ARW, DNG)
COMPLETE METADATA EXTRACTION FOR BOTH FILES AND FOLDERS
"""

import os
import sys
import logging
import argparse
import json
from pathlib import Path
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS
from pillow_heif import register_heif_opener
import folium
from folium.plugins import MarkerCluster
from rich.console import Console
from rich.table import Table
from rich.progress import Progress
from rich.panel import Panel
from datetime import datetime

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Register HEIC support
register_heif_opener()
console = Console()

# Supported image formats
SUPPORTED_FORMATS = {
    '.jpg', '.jpeg', '.png', '.tiff', '.tif', '.webp',  # Web/PC
    '.heic', '.heif',                                    # iOS
    '.cr2', '.nef', '.arw', '.dng'                       # RAW DSLR
}


class ForensicMetadataExtractor:
    """Extract comprehensive forensic metadata from images (file or directory)."""
    
    def __init__(self, single_file_mode=False):
        self.processed_count = 0
        self.gps_found_count = 0
        self.errors = []
        self.single_file_mode = single_file_mode
    
    @staticmethod
    def get_decimal_from_dms(dms, ref):
        """Convert GPS degrees, minutes, seconds to decimal degrees."""
        try:
            degrees = float(dms[0])
            minutes = float(dms[1]) / 60.0
            seconds = float(dms[2]) / 3600.0
            
            decimal = degrees + minutes + seconds
            if ref in ['S', 'W']:
                decimal = -decimal
            return decimal
        except (TypeError, IndexError, ZeroDivisionError, ValueError) as e:
            logger.warning(f"Invalid DMS conversion: {e}")
            return None
    
    @staticmethod
    def get_file_size(image_path):
        """Get file size in MB."""
        try:
            size_bytes = os.path.getsize(image_path)
            return f"{size_bytes / (1024*1024):.2f} MB"
        except Exception:
            return "N/A"
    
    @staticmethod
    def get_file_stats(image_path):
        """Get comprehensive file statistics."""
        try:
            size_bytes = os.path.getsize(image_path)
            size_mb = size_bytes / (1024 * 1024)
            
            mod_time = os.path.getmtime(image_path)
            mod_date = datetime.fromtimestamp(mod_time).strftime('%Y-%m-%d %H:%M:%S')
            
            return {
                "size_mb": f"{size_mb:.2f}",
                "size_bytes": size_bytes,
                "modified": mod_date
            }
        except Exception:
            return {"size_mb": "N/A", "size_bytes": 0, "modified": "N/A"}
    
    def extract_all_exif_data(self, image_path):
        """Extract ALL EXIF tags from image."""
        try:
            with Image.open(image_path) as img:
                exif_data = img._getexif()
                
                if not exif_data:
                    return {}
                
                all_exif = {}
                for tag_id, value in exif_data.items():
                    tag_name = TAGS.get(tag_id, f"Unknown_{tag_id}")
                    try:
                        if isinstance(value, bytes):
                            all_exif[tag_name] = value.decode('utf-8', errors='ignore')
                        else:
                            all_exif[tag_name] = str(value)
                    except Exception:
                        all_exif[tag_name] = f"<Unable to decode>"
                
                return all_exif
        except Exception as e:
            logger.debug(f"Error extracting all EXIF: {e}")
            return {}
    
    def extract_metadata(self, image_path, extract_all_exif=True):
        """Extract comprehensive forensic metadata from image."""
        metadata = {
            "Path": os.path.basename(image_path),
            "Full_Path": image_path,
            "Size": self.get_file_size(image_path),
            "Date": "N/A",
            "Camera": "N/A",
            "Camera_Make": "N/A",
            "Camera_Model": "N/A",
            "Software": "N/A",
            "Lat": None,
            "Lon": None,
            "Lat_Decimal": "N/A",
            "Lon_Decimal": "N/A",
            "Lat_Readable": "N/A",
            "Lon_Readable": "N/A",
            "Altitude": "N/A",
            "GPS_Time": "N/A",
            "GPS_Date": "N/A",
            "Format": Path(image_path).suffix.upper(),
            "Resolution": "N/A",
            "Width": "N/A",
            "Height": "N/A",
            "DPI": "N/A",
            "Color_Mode": "N/A",
            "Lens_Model": "N/A",
            "Focal_Length": "N/A",
            "F_Number": "N/A",
            "All_EXIF": {}
        }
        
        try:
            with Image.open(image_path) as img:
                # Get image properties
                metadata["Resolution"] = f"{img.width}x{img.height}"
                metadata["Width"] = img.width
                metadata["Height"] = img.height
                metadata["Color_Mode"] = img.mode
                metadata["DPI"] = img.info.get('dpi', 'N/A')
                
                # Extract EXIF data
                exif_data = img._getexif()
                if not exif_data:
                    self.processed_count += 1
                    return metadata
                
                gps_info = {}
                
                for tag_id, value in exif_data.items():
                    try:
                        tag_name = TAGS.get(tag_id, tag_id)
                        
                        if tag_name == "DateTimeOriginal":
                            metadata["Date"] = str(value)
                        elif tag_name == "DateTime" and metadata["Date"] == "N/A":
                            metadata["Date"] = str(value)
                        elif tag_name == "Model":
                            metadata["Camera_Model"] = str(value)
                            metadata["Camera"] = str(value)
                        elif tag_name == "Make":
                            metadata["Camera_Make"] = str(value)
                            if metadata["Camera"] == "N/A":
                                metadata["Camera"] = str(value)
                            else:
                                metadata["Camera"] = f"{value} {metadata['Camera']}"
                        elif tag_name == "Software":
                            metadata["Software"] = str(value)
                        elif tag_name == "LensModel":
                            metadata["Lens_Model"] = str(value)
                        elif tag_name == "FocalLength":
                            metadata["Focal_Length"] = str(value)
                        elif tag_name == "FNumber":
                            metadata["F_Number"] = str(value)
                        elif tag_name == "GPSInfo":
                            for gps_tag_id in value:
                                gps_tag_name = GPSTAGS.get(gps_tag_id, gps_tag_id)
                                gps_info[gps_tag_name] = value[gps_tag_id]
                    except Exception as e:
                        logger.debug(f"Error processing EXIF tag: {e}")
                        continue
                
                # Process GPS coordinates
                if "GPSLatitude" in gps_info and "GPSLongitude" in gps_info:
                    lat_ref = gps_info.get("GPSLatitudeRef", "N")
                    lon_ref = gps_info.get("GPSLongitudeRef", "E")
                    
                    lat = self.get_decimal_from_dms(gps_info["GPSLatitude"], lat_ref)
                    lon = self.get_decimal_from_dms(gps_info["GPSLongitude"], lon_ref)
                    
                    if lat is not None and lon is not None:
                        metadata["Lat"] = lat
                        metadata["Lon"] = lon
                        metadata["Lat_Decimal"] = f"{lat:.6f}°{lat_ref}"
                        metadata["Lon_Decimal"] = f"{lon:.6f}°{lon_ref}"
                        
                        # Convert to human-readable format (Degrees Minutes Seconds)
                        lat_abs = abs(lat)
                        lon_abs = abs(lon)
                        
                        lat_deg = int(lat_abs)
                        lat_min = int((lat_abs - lat_deg) * 60)
                        lat_sec = ((lat_abs - lat_deg) * 60 - lat_min) * 60
                        
                        lon_deg = int(lon_abs)
                        lon_min = int((lon_abs - lon_deg) * 60)
                        lon_sec = ((lon_abs - lon_deg) * 60 - lon_min) * 60
                        
                        metadata["Lat_Readable"] = f"{lat_deg}°{lat_min}'{lat_sec:.2f}\"{lat_ref}"
                        metadata["Lon_Readable"] = f"{lon_deg}°{lon_min}'{lon_sec:.2f}\"{lon_ref}"
                        
                        self.gps_found_count += 1
                    
                    # Extract altitude if available
                    if "GPSAltitude" in gps_info:
                        try:
                            altitude = float(gps_info["GPSAltitude"][0])
                            metadata["Altitude"] = f"{altitude:.2f} m"
                        except Exception:
                            pass
                    
                    # GPS timestamp and datestamp
                    if "GPSTimeStamp" in gps_info:
                        metadata["GPS_Time"] = str(gps_info["GPSTimeStamp"])
                    if "GPSDateStamp" in gps_info:
                        metadata["GPS_Date"] = str(gps_info["GPSDateStamp"])
                
                # Extract ALL EXIF tags ALWAYS (for both single file and batch modes)
                metadata["All_EXIF"] = self.extract_all_exif_data(image_path)

        
        except PermissionError:
            msg = f"Permission denied: {image_path}"
            logger.error(msg)
            self.errors.append(msg)
        except Exception as e:
            msg = f"Error processing {os.path.basename(image_path)}: {str(e)}"
            logger.error(msg)
            self.errors.append(msg)
        
        self.processed_count += 1
        return metadata


def display_single_file_metadata(metadata):
    """Display detailed metadata for single file."""
    
    console.print("\n" + "="*100)
    console.print("[bold cyan]📊 FORENSIC METADATA ANALYSIS - SINGLE IMAGE[/bold cyan]")
    console.print("="*100 + "\n")
    
    # File Information
    console.print("[bold green]📁 FILE INFORMATION[/bold green]")
    file_table = Table(show_header=False, box=None)
    file_table.add_row("  Path:", f"[yellow]{metadata['Full_Path']}[/yellow]")
    file_table.add_row("  Filename:", f"[yellow]{metadata['Path']}[/yellow]")
    file_table.add_row("  Format:", f"[yellow]{metadata['Format']}[/yellow]")
    file_table.add_row("  Size:", f"[yellow]{metadata['Size']}[/yellow]")
    console.print(file_table)
    
    # Image Properties
    console.print("\n[bold green]🖼️  IMAGE PROPERTIES[/bold green]")
    img_table = Table(show_header=False, box=None)
    img_table.add_row("  Resolution:", f"[cyan]{metadata['Resolution']}[/cyan]")
    img_table.add_row("  Width:", f"[cyan]{metadata['Width']}px[/cyan]")
    img_table.add_row("  Height:", f"[cyan]{metadata['Height']}px[/cyan]")
    img_table.add_row("  Color Mode:", f"[cyan]{metadata['Color_Mode']}[/cyan]")
    img_table.add_row("  DPI:", f"[cyan]{metadata['DPI']}[/cyan]")
    console.print(img_table)
    
    # EXIF Data
    console.print("\n[bold green]⚙️  EXIF METADATA[/bold green]")
    exif_table = Table(show_header=False, box=None)
    exif_table.add_row("  Date Captured:", f"[magenta]{metadata['Date']}[/magenta]")
    exif_table.add_row("  Camera Make:", f"[magenta]{metadata['Camera_Make']}[/magenta]")
    exif_table.add_row("  Camera Model:", f"[magenta]{metadata['Camera_Model']}[/magenta]")
    exif_table.add_row("  Software:", f"[magenta]{metadata['Software']}[/magenta]")
    console.print(exif_table)
    
    # Lens Information
    if metadata["Lens_Model"] != "N/A" or metadata["Focal_Length"] != "N/A":
        console.print("\n[bold green]📷 LENS INFORMATION[/bold green]")
        lens_table = Table(show_header=False, box=None)
        lens_table.add_row("  Lens Model:", f"[blue]{metadata['Lens_Model']}[/blue]")
        lens_table.add_row("  Focal Length:", f"[blue]{metadata['Focal_Length']}[/blue]")
        lens_table.add_row("  F Number:", f"[blue]{metadata['F_Number']}[/blue]")
        console.print(lens_table)
    
    # GPS Data
    console.print("\n[bold green]🌍 GPS & LOCATION DATA[/bold green]")
    gps_table = Table(show_header=False, box=None)
    
    if metadata["Lat"] and metadata["Lon"]:
        gps_table.add_row("  Latitude (Decimal):", f"[yellow]{metadata['Lat_Decimal']}[/yellow]")
        gps_table.add_row("  Latitude (DMS):", f"[yellow]{metadata['Lat_Readable']}[/yellow]")
        gps_table.add_row("  Longitude (Decimal):", f"[yellow]{metadata['Lon_Decimal']}[/yellow]")
        gps_table.add_row("  Longitude (DMS):", f"[yellow]{metadata['Lon_Readable']}[/yellow]")
        gps_table.add_row("  Altitude:", f"[yellow]{metadata['Altitude']}[/yellow]")
        gps_table.add_row("  GPS Time:", f"[yellow]{metadata['GPS_Time']}[/yellow]")
        gps_table.add_row("  GPS Date:", f"[yellow]{metadata['GPS_Date']}[/yellow]")
    else:
        gps_table.add_row("  Location:", f"[dim]No GPS data found[/dim]")
    
    console.print(gps_table)

    
    # All EXIF Tags
    if metadata["All_EXIF"]:
        console.print("\n[bold green]📋 ALL EXIF TAGS (Complete)[/bold green]")
        exif_detail_table = Table(title="Complete EXIF Data", show_lines=True)
        exif_detail_table.add_column("Tag Name", style="cyan", max_width=30)
        exif_detail_table.add_column("Value", style="green", max_width=60)
        
        for tag, value in sorted(metadata["All_EXIF"].items()):
            exif_detail_table.add_row(tag, str(value)[:100])
        
        console.print(exif_detail_table)
    
    console.print("\n" + "="*100)


def display_batch_metadata_detailed(metadata_list):
    """Display detailed metadata for batch processing - one file at a time."""
    
    for idx, data in enumerate(metadata_list, 1):
        console.print(f"\n[bold cyan]📄 FILE {idx}/{len(metadata_list)}: {data['Path']}[/bold cyan]")
        console.print("─" * 100)
        
        # File Info
        console.print("[bold green]📁 File Info[/bold green]")
        console.print(f"  Path: [yellow]{data['Full_Path']}[/yellow]")
        console.print(f"  Size: [yellow]{data['Size']}[/yellow]")
        console.print(f"  Format: [yellow]{data['Format']}[/yellow]")
        
        # Image Properties
        console.print("\n[bold green]🖼️  Image Properties[/bold green]")
        console.print(f"  Resolution: [cyan]{data['Resolution']}[/cyan]")
        console.print(f"  Color Mode: [cyan]{data['Color_Mode']}[/cyan]")
        
        # EXIF Data
        console.print("\n[bold green]⚙️  EXIF Metadata[/bold green]")
        console.print(f"  Date: [magenta]{data['Date']}[/magenta]")
        console.print(f"  Camera: [magenta]{data['Camera']}[/magenta]")
        console.print(f"  Software: [magenta]{data['Software']}[/magenta]")
        
        # Lens Info
        if data["Lens_Model"] != "N/A":
            console.print(f"  Lens: [blue]{data['Lens_Model']}[/blue]")
        

        # GPS Data
        if data["Lat"] and data["Lon"]:
            console.print("\n[bold green]🌍 GPS Location[/bold green]")
            console.print(f"  Latitude (Decimal): [yellow]{data['Lat_Decimal']}[/yellow]")
            console.print(f"  Latitude (DMS): [yellow]{data['Lat_Readable']}[/yellow]")
            console.print(f"  Longitude (Decimal): [yellow]{data['Lon_Decimal']}[/yellow]")
            console.print(f"  Longitude (DMS): [yellow]{data['Lon_Readable']}[/yellow]")
            console.print(f"  Altitude: [yellow]{data['Altitude']}[/yellow]")
        else:
            console.print("\n[bold green]🌍 GPS Location[/bold green]")
            console.print(f"  [dim]No GPS data found[/dim]")

        
        # All EXIF Tags for this file
        if data["All_EXIF"]:
            console.print("\n[bold green]📋 All EXIF Tags[/bold green]")
            exif_detail_table = Table(show_lines=True)
            exif_detail_table.add_column("Tag", style="cyan", max_width=30)
            exif_detail_table.add_column("Value", style="green", max_width=60)
            
            for tag, value in sorted(data["All_EXIF"].items()):
                exif_detail_table.add_row(tag, str(value)[:100])
            
            console.print(exif_detail_table)


def display_batch_metadata_table(metadata_list):
    """Display metadata table for batch processing - summary view."""
    table = Table(title="📊 Forensic Metadata Report - Batch Analysis (Summary)", show_lines=True)
    table.add_column("File Name", style="cyan", max_width=20)
    table.add_column("Date/Time", style="green", max_width=19)
    table.add_column("Device Model", style="magenta", max_width=20)
    table.add_column("Coordinates", style="yellow", max_width=20)
    table.add_column("Size", style="blue")
    table.add_column("Resolution", style="white")
    
    for data in metadata_list:
        geo_str = "No GPS" if not (data["Lat"] and data["Lon"]) else f"{data['Lat']:.5f}, {data['Lon']:.5f}"
        table.add_row(
            data["Path"],
            data["Date"],
            data["Camera"],
            geo_str,
            data["Size"],
            data.get("Resolution", "N/A")
        )
    
    console.print(table)


def create_html_map(metadata_list, output_file):
    """Generate interactive Folium map with all evidence markers."""
    if not any(m["Lat"] and m["Lon"] for m in metadata_list):
        console.print("[yellow]⚠️  No geolocation data found in any images.[/]")
        return False
    
    # Filter images with GPS data
    gps_images = [m for m in metadata_list if m["Lat"] and m["Lon"]]
    
    # Calculate center point
    avg_lat = sum(m["Lat"] for m in gps_images) / len(gps_images)
    avg_lon = sum(m["Lon"] for m in gps_images) / len(gps_images)
    
    # Create map
    evidence_map = folium.Map(
        location=[avg_lat, avg_lon],
        zoom_start=12,
        tiles="OpenStreetMap"
    )
    
    # Add marker cluster for better visualization
    marker_cluster = MarkerCluster().add_to(evidence_map)
    
    # Add individual markers
    for data in gps_images:
        popup_text = f"""
        <b>File:</b> {data['Path']}<br>
        <b>Date:</b> {data['Date']}<br>
        <b>Camera:</b> {data['Camera']}<br>
        <b>Software:</b> {data['Software']}<br>
        <b>Size:</b> {data['Size']}<br>
        <b>Resolution:</b> {data.get('Resolution', 'N/A')}<br>
        <b>Altitude:</b> {data['Altitude']}<br>
        <b>Format:</b> {data['Format']}<br>
        <b>Lens:</b> {data['Lens_Model']}<br>
        <b>GPS Time:</b> {data['GPS_Time']}
        """
        
        folium.Marker(
            location=[data["Lat"], data["Lon"]],
            popup=folium.Popup(popup_text, max_width=300),
            icon=folium.Icon(color="red", icon="camera", prefix="fa"),
            tooltip=data['Path']
        ).add_to(marker_cluster)
    
    # Save map
    evidence_map.save(output_file)
    console.print(f"[bold green]✓ Interactive map saved to:[/] [cyan]{output_file}[/]")
    return True


def create_single_image_map(metadata, output_file):
    """Generate map for single image with GPS data."""
    
    if not (metadata["Lat"] and metadata["Lon"]):
        console.print("[yellow]⚠️  No GPS coordinates found in image.[/]")
        return False
    
    lat = metadata["Lat"]
    lon = metadata["Lon"]
    
    # Create map centered on image location
    image_map = folium.Map(
        location=[lat, lon],
        zoom_start=15,
        tiles="OpenStreetMap"
    )
    
    # Add marker with detailed popup
    popup_html = f"""
    <div style="font-family: Arial; font-size: 12px; width: 300px;">
        <h4 style="margin: 5px 0;">{metadata['Path']}</h4>
        <hr style="margin: 5px 0;">
        <b>Date:</b> {metadata['Date']}<br>
        <b>Camera:</b> {metadata['Camera']}<br>
        <b>Lens:</b> {metadata['Lens_Model']}<br>
        <b>Software:</b> {metadata['Software']}<br>
        <b>Resolution:</b> {metadata['Resolution']}<br>
        <b>File Size:</b> {metadata['Size']}<br>
        <b>Latitude:</b> {lat:.6f}<br>
        <b>Longitude:</b> {lon:.6f}<br>
        <b>Altitude:</b> {metadata['Altitude']}<br>
        <b>GPS Time:</b> {metadata['GPS_Time']}<br>
        <b>GPS Date:</b> {metadata['GPS_Date']}<br>
    </div>
    """
    
    folium.Marker(
        location=[lat, lon],
        popup=folium.Popup(popup_html, max_width=350),
        icon=folium.Icon(color="red", icon="camera", prefix="fa"),
        tooltip=metadata['Path']
    ).add_to(image_map)
    
    # Add circle around location
    folium.Circle(
        location=[lat, lon],
        radius=50,
        color='red',
        fill=True,
        fillColor='red',
        fillOpacity=0.2,
        popup="GPS Location"
    ).add_to(image_map)
    
    # Save map
    image_map.save(output_file)
    console.print(f"[bold green]✓ Map saved:[/bold green] [cyan]{output_file}[/cyan]")
    return True


def export_metadata_json(metadata, output_file):
    """Export metadata as JSON file."""
    try:
        def clean_metadata(obj):
            if isinstance(obj, dict):
                return {k: clean_metadata(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [clean_metadata(i) for i in obj]
            elif obj is None:
                return "N/A"
            else:
                return obj
        
        clean_data = clean_metadata(metadata)
        
        with open(output_file, 'w') as f:
            json.dump(clean_data, f, indent=2)
        
        console.print(f"[bold green]✓ JSON export:[/bold green] [cyan]{output_file}[/cyan]")
        return True
    except Exception as e:
        logger.error(f"Error exporting JSON: {e}")
        return False


def main():
    parser = argparse.ArgumentParser(
        description="🔍 Multi-Format Forensic Metadata & GPS Extractor (COMPLETE INFO FOR BOTH FILES & FOLDERS)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
SINGLE FILE EXAMPLES:
  python3 forensic_analyzer.py -f photo.jpg
  python3 forensic_analyzer.py -f image.heic -m map.html -j metadata.json -v

BATCH DIRECTORY EXAMPLES (WITH COMPLETE INFO):
  python3 forensic_analyzer.py -d ./evidence/
  python3 forensic_analyzer.py -d ./evidence --detailed
  python3 forensic_analyzer.py -d /seized_device -o crime_scene_map.html --detailed

HYBRID (Process either file OR folder):
  python3 forensic_analyzer.py -i /path/to/photo.jpg
  python3 forensic_analyzer.py -i /path/to/directory/
        """
    )
    
    # Create mutually exclusive group for input
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument("-f", "--file", help="Single image file to analyze")
    input_group.add_argument("-d", "--dir", help="Directory containing images")
    input_group.add_argument("-i", "--input", help="Auto-detect: file or directory")
    
    parser.add_argument("-m", "--map", default=None, help="Output HTML map filename")
    parser.add_argument("-o", "--output", default="crime_scene_map.html", help="Output map for batch (default: crime_scene_map.html)")
    parser.add_argument("-j", "--json", default=None, help="Export metadata as JSON")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose logging")
    parser.add_argument("--detailed", action="store_true", help="Show detailed metadata for each file in batch mode")
    
    args = parser.parse_args()
    
    # Determine input path and mode
    input_path = args.file or args.dir or args.input
    is_single_file = False
    
    # Validate input
    if not os.path.exists(input_path):
        console.print(f"[bold red]✗ Error:[/bold red] Path '{input_path}' not found.")
        sys.exit(1)
    
    # Determine if file or directory
    if os.path.isfile(input_path):
        is_single_file = True
        if Path(input_path).suffix.lower() not in SUPPORTED_FORMATS:
            console.print(f"[bold red]✗ Error:[/bold red] Unsupported format.")
            console.print(f"[dim]Supported: {', '.join(sorted(SUPPORTED_FORMATS))}[/dim]")
            sys.exit(1)
    elif not os.path.isdir(input_path):
        console.print(f"[bold red]✗ Error:[/bold red] '{input_path}' is neither file nor directory.")
        sys.exit(1)
    
    # ============ SINGLE FILE MODE ============
    if is_single_file:
        console.print(f"\n[bold cyan]📂 SINGLE FILE MODE[/bold cyan]")
        console.print(f"[bold cyan]🔍 Analyzing:[/bold cyan] [yellow]{input_path}[/yellow]\n")
        
        extractor = ForensicMetadataExtractor(single_file_mode=True)
        metadata = extractor.extract_metadata(input_path, extract_all_exif=True)
        
        # Display results
        display_single_file_metadata(metadata)
        
        # Generate map if GPS found and requested
        if args.map:
            console.print("\n[bold cyan]🗺️  Generating map...[/bold cyan]")
            create_single_image_map(metadata, args.map)
        elif metadata["Lat"] and metadata["Lon"]:
            console.print("\n[dim]💡 Tip: Use -m/--map to generate location map[/dim]")
        
        # Export JSON if requested
        if args.json:
            console.print(f"[bold cyan]📄 Exporting metadata...[/bold cyan]")
            export_metadata_json(metadata, args.json)
        
        # Show verbose info
        if args.verbose:
            console.print("[bold cyan]📊 Metadata Summary:[/bold cyan]")
            console.print(f"  GPS Found: {'[green]Yes[/green]' if metadata['Lat'] and metadata['Lon'] else '[red]No[/red]'}")
            console.print(f"  EXIF Tags: {len(metadata['All_EXIF'])} tags extracted")
        
        console.print("\n[bold green]✓ Analysis complete![/bold green]\n")
    
    # ============ BATCH DIRECTORY MODE ============
    else:
        console.print(f"\n[bold cyan]📁 BATCH PROCESSING MODE[/bold cyan]")
        console.print(f"[bold cyan]📂 Directory:[/bold cyan] [yellow]{input_path}[/yellow]\n")
        
        # Find image files
        image_files = [
            os.path.join(input_path, f) for f in os.listdir(input_path)
            if Path(f).suffix.lower() in SUPPORTED_FORMATS and os.path.isfile(os.path.join(input_path, f))
        ]
        
        if not image_files:
            console.print("[yellow]⚠️ No supported image formats found.[/]")
            console.print(f"[dim]Supported: {', '.join(sorted(SUPPORTED_FORMATS))}[/dim]")
            sys.exit(1)
        
        console.print(f"[bold green]🔍 Processing {len(image_files)} images for forensic artifacts...[/]\n")
        
        # Extract metadata (ALWAYS extract all EXIF for complete info)
        extractor = ForensicMetadataExtractor(single_file_mode=False)
        metadata_list = []
        
        with Progress() as progress:
            task = progress.add_task("[cyan]Extracting metadata...", total=len(image_files))
            for img_path in image_files:
                data = extractor.extract_metadata(img_path, extract_all_exif=True)
                metadata_list.append(data)
                progress.update(task, advance=1)
        
        # Display results based on --detailed flag
        if args.detailed:
            console.print("\n[bold cyan]📋 DETAILED VIEW - Complete Metadata for Each File[/bold cyan]\n")
            display_batch_metadata_detailed(metadata_list)
        else:
            console.print("\n[bold cyan]📋 SUMMARY VIEW - Quick Overview[/bold cyan]\n")
            display_batch_metadata_table(metadata_list)
            console.print("\n[dim]💡 Tip: Use --detailed flag to see complete information for each file[/dim]")
            console.print("[dim]   Example: python3 forensic_analyzer.py -d ./evidence --detailed[/dim]\n")
        
        # Generate map
        console.print()
        output_map = args.map or args.output
        create_html_map(metadata_list, output_map)
        
        # Export JSON if requested
        if args.json:
            console.print(f"[bold cyan]📄 Exporting metadata...[/bold cyan]")
            export_metadata_json(metadata_list, args.json)
        
        # Summary statistics
        console.print(f"\n[bold blue]📈 Summary:[/]")
        console.print(f"  • Total files processed: [cyan]{extractor.processed_count}[/]")
        console.print(f"  • Images with GPS data: [green]{extractor.gps_found_count}[/]")
        console.print(f"  • EXIF tags extracted: [yellow]Complete metadata for all files[/yellow]")
        
        if extractor.errors:
            console.print(f"  • Errors encountered: [red]{len(extractor.errors)}[/]")
            if args.verbose:
                for error in extractor.errors:
                    console.print(f"    [red]✗[/] {error}")
        
        console.print()


if __name__ == "__main__":
    main()
